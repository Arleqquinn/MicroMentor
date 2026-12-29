import '../models/course_model.dart';
import 'api_client.dart';

class DatabaseService {
  final ApiClient _api;

  DatabaseService({ApiClient? api}) : _api = api ?? ApiClient.instance;

  Future<List<Course>> getCourses() async {
    final items = await _api.request('GET', '/courses') as List;
    return items.map((item) => Course.fromJson(item)).toList();
  }

  Future<List<Lesson>> getLessons(String courseId) async {
    final path = '/courses/${Uri.encodeComponent(courseId)}/lessons';
    final items = await _api.request('GET', path) as List;
    return items.map((item) => Lesson.fromJson(item)).toList();
  }

  Future<void> updateUserName(String newName) async {
    await _api.request('PATCH', '/me', {'name': newName.trim()});
  }

  Future<Map<String, dynamic>> getUserStats() async {
    return await _api.request('GET', '/me') as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> getDailyPlan() async {
    final data = await _api.request('GET', '/me/plan');
    final fresh = data['new'];
    final review = data['review'];
    return {
      'newCourse': fresh == null ? null : Course.fromJson(fresh['course']),
      'newLesson': fresh == null ? null : Lesson.fromJson(fresh['lesson']),
      'reviewCourse': review == null ? null : Course.fromJson(review['course']),
      'reviewLesson': review == null ? null : Lesson.fromJson(review['lesson']),
      'reviewStatusText': data['reviewStatusText'],
    };
  }

  Future<Map<String, dynamic>> saveProgress(String lessonId) async {
    return await _api.request('POST', '/me/completions', {'lessonId': lessonId})
        as Map<String, dynamic>;
  }
}
