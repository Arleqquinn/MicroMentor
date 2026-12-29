import 'package:flutter/material.dart';

import 'screens/auth_screen.dart';
import 'screens/home_screen.dart';
import 'screens/profile_screen.dart';
import 'services/auth_service.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await AuthService().restore();
  runApp(const MicroMentorApp());
}

class MicroMentorApp extends StatelessWidget {
  const MicroMentorApp({super.key});

  @override
  Widget build(BuildContext context) => ValueListenableBuilder<String?>(
    valueListenable: AuthService().email,
    builder: (context, email, _) => MaterialApp(
      // Clear course and quiz routes when a session expires or changes.
      key: ValueKey(email),
      title: 'MicroMentor',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorSchemeSeed: Colors.deepPurple,
        fontFamily: 'OpenSans',
        useMaterial3: true,
        scaffoldBackgroundColor: const Color(0xfff8f8fc),
        appBarTheme: const AppBarTheme(
          backgroundColor: Colors.white,
          surfaceTintColor: Colors.white,
        ),
      ),
      builder: (context, child) => ColoredBox(
        color: const Color(0xffefedf6),
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 820),
            child: child,
          ),
        ),
      ),
      home: email == null ? const AuthScreen() : const MainNavigation(),
    ),
  );
}

class MainNavigation extends StatefulWidget {
  const MainNavigation({super.key});
  @override
  State<MainNavigation> createState() => _MainNavigationState();
}

class _MainNavigationState extends State<MainNavigation> {
  int _currentIndex = 0;
  @override
  Widget build(BuildContext context) => Scaffold(
    body: _currentIndex == 0 ? const HomeScreen() : const ProfileScreen(),
    bottomNavigationBar: BottomNavigationBar(
      currentIndex: _currentIndex,
      onTap: (index) => setState(() => _currentIndex = index),
      items: const [
        BottomNavigationBarItem(icon: Icon(Icons.school), label: 'Обучение'),
        BottomNavigationBarItem(icon: Icon(Icons.person), label: 'Профиль'),
      ],
    ),
  );
}
