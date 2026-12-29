import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:micro_mentor/main.dart';
import 'package:micro_mentor/models/course_model.dart';
import 'package:micro_mentor/screens/lesson_list_screen.dart';
import 'package:micro_mentor/services/api_client.dart';
import 'package:micro_mentor/services/auth_service.dart';
import 'package:micro_mentor/services/database_service.dart';

void main() {
  test(
    'Read the plan and post a completion using the same credentials',
    () async {
      final client = MockClient((request) async {
        expect(request.headers['Authorization'], 'Bearer test');
        if (request.method == 'GET') {
          expect(request.url.path, '/api/me/plan');
          return http.Response.bytes(
            utf8.encode(
              jsonEncode({
                'new': {
                  'course': {'id': 'py', 'title': 'Python', 'category': 'IT'},
                  'lesson': {
                    'id': 'l1',
                    'title': 'Переменные',
                    'content': 'Краткое описание',
                    'questions': [
                      {
                        'question': 'Сколько будет 2 + 2?',
                        'answers': ['3', '4'],
                        'correctIndex': 1,
                      },
                    ],
                  },
                },
                'review': null,
                'reviewStatusText': 'Повторение станет доступно завтра',
              }),
            ),
            200,
          );
        }
        expect(request.method, 'POST');
        expect(request.url.path, '/api/me/completions');
        expect(jsonDecode(request.body), {'lessonId': 'l1'});
        return http.Response('{"points":10}', 200);
      });
      final api = ApiClient(base: 'http://localhost/api/', client: client)
        ..token = 'test';
      final service = DatabaseService(api: api);
      final plan = await service.getDailyPlan();
      expect(plan['newLesson'].title, 'Переменные');
      expect(plan['newLesson'].questions.single.correctIndex, 1);
      expect(plan['reviewLesson'], isNull);
      final result = await service.saveProgress(plan['newLesson'].id);
      expect(result['points'], 10);
    },
  );

  test('Only an expired authenticated session triggers logout', () async {
    var count = 0;
    final api = ApiClient(
      base: 'https://example.org/api',
      client: MockClient((_) async => http.Response('', 401)),
    )..onUnauthorized = () => count++;
    await expectLater(
      api.request('POST', '/auth/login'),
      throwsA(isA<ApiError>()),
    );
    expect(count, 0);
    api.token = 'expired';
    await expectLater(api.request('GET', '/me'), throwsA(isA<ApiError>()));
    expect(count, 1);
  });

  testWidgets('User can switch to registration and see password validation', (
    tester,
  ) async {
    await tester.pumpWidget(const MicroMentorApp());
    expect(find.text('Войти'), findsOneWidget);
    await tester.tap(find.text('Нет аккаунта? Создать'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).first, 'demo@example.org');
    await tester.enterText(find.byType(TextField).last, 'short');
    await tester.ensureVisible(find.text('Зарегистрироваться'));
    await tester.tap(find.text('Зарегистрироваться'));
    await tester.pumpAndSettle();
    expect(
      find.text('Пароль должен содержать от 8 до 128 символов'),
      findsOneWidget,
    );
  });

  testWidgets('Demo progress is optional and only shown at registration', (
    tester,
  ) async {
    await tester.pumpWidget(const MicroMentorApp());
    final label = find.text('Загрузить пример прогресса');
    expect(label, findsNothing);
    await tester.tap(find.text('Нет аккаунта? Создать'));
    await tester.pumpAndSettle();
    expect(find.text('8 уроков • 80 баллов • 2 достижения'), findsOneWidget);
    final tile = find.widgetWithText(
      CheckboxListTile,
      'Загрузить пример прогресса',
    );
    expect(tester.widget<CheckboxListTile>(tile).value, isFalse);
    await tester.ensureVisible(label);
    await tester.tap(label);
    await tester.pumpAndSettle();
    expect(tester.widget<CheckboxListTile>(tile).value, isTrue);
    final login = find.text('Уже есть аккаунт? Войти');
    await tester.ensureVisible(login);
    await tester.tap(login);
    await tester.pumpAndSettle();
    expect(label, findsNothing);
  });

  test(
    'Only explicitly requested demo registration sends demoProgress',
    () async {
      final sent = <http.Request>[];
      final api = ApiClient(
        base: 'http://localhost/api',
        client: MockClient((request) async {
          sent.add(request);
          return http.Response('', 409);
        }),
      );
      final auth = AuthService.withApi(api);
      for (final (login, demo) in [
        (false, false),
        (false, true),
        (true, true),
      ]) {
        await auth.authenticate(
          'demo@example.org',
          'examplePassword',
          login: login,
          remember: false,
          demoProgress: demo,
        );
      }
      expect(sent.map((r) => r.url.path), [
        '/api/auth/register',
        '/api/auth/register',
        '/api/auth/login',
      ]);
      expect(sent.every((r) => r.method == 'POST'), isTrue);
      expect(jsonDecode(sent[0].body), isNot(contains('demoProgress')));
      expect(jsonDecode(sent[1].body)['demoProgress'], isTrue);
      expect(jsonDecode(sent[2].body), isNot(contains('demoProgress')));
    },
  );

  testWidgets('An undated completion uses the last study day for review', (
    tester,
  ) async {
    final api = ApiClient(
      base: 'http://localhost/api',
      client: MockClient((request) async {
        final data = switch (request.url.path) {
          '/api/me' => {
            'today': '2026-06-29',
            'lastStudyDate': '2026-06-28',
            'completed': ['one'],
            'lessonCompletionDates': {},
          },
          '/api/courses' => [
            {
              'id': 'sql',
              'title': 'SQL',
              'completedCount': 1,
              'lessonCount': 2,
            },
          ],
          '/api/courses/sql/lessons' => [
            {'id': 'one', 'title': 'SELECT'},
            {'id': 'two', 'title': 'WHERE'},
          ],
          _ => throw StateError('Unexpected path'),
        };
        return http.Response(jsonEncode(data), 200);
      }),
    );
    final db = DatabaseService(api: api);
    final Course course = (await db.getCourses()).single;
    expect(course.completedCount, 1);
    expect(course.lessonCount, 2);
    await tester.pumpWidget(
      MaterialApp(
        home: LessonListScreen(course: course, database: db),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Доступен для повторения'), findsOneWidget);
    expect(find.text('Новый урок'), findsOneWidget);
    expect(find.text('Пройден сегодня'), findsNothing);
  });
}
