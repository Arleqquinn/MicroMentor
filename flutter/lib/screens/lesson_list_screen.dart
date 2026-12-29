import 'package:flutter/material.dart';
import '../models/course_model.dart';
import '../services/database_service.dart';
import 'lesson_detail_screen.dart';

class LessonListScreen extends StatefulWidget {
  final Course course;
  final DatabaseService? database;

  const LessonListScreen({super.key, required this.course, this.database});

  @override
  State<LessonListScreen> createState() => _LessonListScreenState();
}

class _LessonListScreenState extends State<LessonListScreen> {
  late final DatabaseService _db = widget.database ?? DatabaseService();

  late Future<List<Lesson>> _lessons;
  Map<String, DateTime?> completionDates = {};
  DateTime? lastStudyDate;
  DateTime today = DateTime.now().toUtc();

  @override
  void initState() {
    super.initState();
    _lessons = _load();
  }

  Future<List<Lesson>> _load() async {
    final stats = await _db.getUserStats();
    today = stats['today'] == null
        ? DateTime.now().toUtc()
        : DateTime.parse(stats['today'] as String);
    lastStudyDate = DateTime.tryParse(stats['lastStudyDate'] ?? '');
    final dates = stats['lessonCompletionDates'] as Map<String, dynamic>? ?? {};
    // Imported progress can include completed lessons with no recorded date.
    completionDates = {
      for (final id in List<String>.from(stats['completed'] ?? [])) id: null,
      for (final entry in dates.entries)
        entry.key: DateTime.tryParse(entry.value ?? ''),
    };
    return _db.getLessons(widget.course.id);
  }

  Future<void> _loadProgress() async {
    if (!mounted) return;
    setState(() => _lessons = _load());
    try {
      await _lessons;
    } catch (_) {
      // The FutureBuilder shows the retry button.
    }
  }

  bool _isReviewAvailable(String lessonId) {
    if (!completionDates.containsKey(lessonId)) return false;
    final date = completionDates[lessonId] ?? lastStudyDate;
    if (date == null) return false;
    return DateTime.utc(
      date.year,
      date.month,
      date.day,
    ).isBefore(DateTime.utc(today.year, today.month, today.day));
  }

  String _statusText(Lesson lesson) {
    final isDone = completionDates.containsKey(lesson.id);
    if (!isDone) return 'Новый урок';

    if (_isReviewAvailable(lesson.id)) {
      return 'Доступен для повторения';
    }

    return completionDates[lesson.id] == null ? 'Пройден' : 'Пройден сегодня';
  }

  Color _statusColor(Lesson lesson) {
    final isDone = completionDates.containsKey(lesson.id);
    if (!isDone) return Colors.blue;

    if (_isReviewAvailable(lesson.id)) {
      return Colors.orange;
    }

    return Colors.green;
  }

  IconData _statusIcon(Lesson lesson) {
    final isDone = completionDates.containsKey(lesson.id);
    if (!isDone) return Icons.radio_button_off;

    if (_isReviewAvailable(lesson.id)) {
      return Icons.refresh;
    }

    return Icons.check_circle;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(widget.course.title), centerTitle: true),
      body: FutureBuilder<List<Lesson>>(
        future: _lessons,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return Center(child: CircularProgressIndicator());
          }

          if (!snapshot.hasData || snapshot.data!.isEmpty) {
            return Center(
              child: TextButton(
                onPressed: _loadProgress,
                child: const Text('Уроки недоступны. Попробовать снова'),
              ),
            );
          }

          final lessons = snapshot.data!;

          return RefreshIndicator(
            onRefresh: _loadProgress,
            child: ListView.builder(
              padding: EdgeInsets.all(12),
              itemCount: lessons.length,
              itemBuilder: (context, index) {
                final lesson = lessons[index];
                final color = _statusColor(lesson);

                return Container(
                  margin: EdgeInsets.only(bottom: 12),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(18),
                    boxShadow: [
                      BoxShadow(
                        color: Colors.black.withValues(alpha: 0.04),
                        blurRadius: 10,
                        offset: Offset(0, 4),
                      ),
                    ],
                  ),
                  child: ListTile(
                    contentPadding: EdgeInsets.symmetric(
                      horizontal: 16,
                      vertical: 10,
                    ),
                    leading: CircleAvatar(
                      backgroundColor: color.withValues(alpha: 0.12),
                      child: Icon(_statusIcon(lesson), color: color),
                    ),
                    title: Text(
                      lesson.title,
                      style: TextStyle(fontWeight: FontWeight.bold),
                    ),
                    subtitle: Padding(
                      padding: const EdgeInsets.only(top: 6),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text("Урок ${index + 1}"),
                          SizedBox(height: 6),
                          Container(
                            padding: EdgeInsets.symmetric(
                              horizontal: 10,
                              vertical: 6,
                            ),
                            decoration: BoxDecoration(
                              color: color.withValues(alpha: 0.10),
                              borderRadius: BorderRadius.circular(12),
                            ),
                            child: Text(
                              _statusText(lesson),
                              style: TextStyle(
                                color: color,
                                fontSize: 12,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                    trailing: Icon(Icons.play_arrow, size: 18),
                    onTap: () async {
                      await Navigator.push(
                        context,
                        MaterialPageRoute(
                          builder: (c) => LessonDetailScreen(lesson: lesson),
                        ),
                      );
                      await _loadProgress();
                    },
                  ),
                );
              },
            ),
          );
        },
      ),
    );
  }
}
