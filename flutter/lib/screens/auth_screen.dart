import 'package:flutter/material.dart';
import '../services/auth_service.dart';

class AuthScreen extends StatefulWidget {
  const AuthScreen({super.key});

  @override
  State<AuthScreen> createState() => _AuthScreenState();
}

class _AuthScreenState extends State<AuthScreen> {
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();

  bool isLogin = true;
  bool isLoading = false;
  bool remember = false;
  bool demoProgress = false;
  bool hidePassword = true;

  Future<void> _submit() async {
    if (isLoading) return;
    FocusScope.of(context).unfocus();
    final email = _emailController.text.trim();
    final password = _passwordController.text;
    if (!email.contains('@')) {
      _message('Введите корректный email');
      return;
    }
    if (password.length < 8 || password.length > 128) {
      _message('Пароль должен содержать от 8 до 128 символов');
      return;
    }

    setState(() => isLoading = true);
    final error = await AuthService().authenticate(
      email,
      password,
      login: isLogin,
      remember: remember,
      demoProgress: demoProgress,
    );
    if (!mounted) return;
    if (error != null) _message(error);
    setState(() => isLoading = false);
  }

  void _message(String text) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(text)));
  }

  @override
  void dispose() {
    _emailController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 390),
              child: AutofillGroup(
                child: Column(
                  children: [
                    const CircleAvatar(
                      backgroundColor: Colors.deepPurple,
                      radius: 36,
                      child: Icon(Icons.school, size: 40, color: Colors.white),
                    ),
                    const SizedBox(height: 16),
                    const Text(
                      'MicroMentor',
                      style: TextStyle(
                        fontSize: 30,
                        fontWeight: FontWeight.bold,
                        color: Colors.deepPurple,
                      ),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      isLogin
                          ? 'Войдите в аккаунт'
                          : 'Создайте аккаунт для обучения',
                      style: TextStyle(color: Colors.grey[700]),
                    ),
                    const SizedBox(height: 32),
                    TextField(
                      controller: _emailController,
                      keyboardType: TextInputType.emailAddress,
                      textInputAction: TextInputAction.next,
                      autofillHints: const [AutofillHints.email],
                      autocorrect: false,
                      decoration: InputDecoration(
                        labelText: 'Email',
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(14),
                        ),
                      ),
                    ),
                    const SizedBox(height: 16),
                    TextField(
                      controller: _passwordController,
                      obscureText: hidePassword,
                      onSubmitted: (_) => _submit(),
                      autocorrect: false,
                      enableSuggestions: false,
                      autofillHints: [
                        isLogin
                            ? AutofillHints.password
                            : AutofillHints.newPassword,
                      ],
                      decoration: InputDecoration(
                        labelText: 'Пароль',
                        helperText: isLogin ? null : 'От 8 до 128 символов',
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(14),
                        ),
                        suffixIcon: IconButton(
                          tooltip: hidePassword
                              ? 'Показать пароль'
                              : 'Скрыть пароль',
                          onPressed: () =>
                              setState(() => hidePassword = !hidePassword),
                          icon: Icon(
                            hidePassword
                                ? Icons.visibility
                                : Icons.visibility_off,
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(height: 6),
                    CheckboxListTile(
                      title: const Text('Запомнить меня на этом устройстве'),
                      value: remember,
                      contentPadding: EdgeInsets.zero,
                      controlAffinity: ListTileControlAffinity.leading,
                      onChanged: isLoading
                          ? null
                          : (value) =>
                                setState(() => remember = value ?? false),
                    ),
                    if (!isLogin)
                      CheckboxListTile(
                        title: const Text('Загрузить пример прогресса'),
                        subtitle: const Text(
                          '8 уроков • 80 баллов • 2 достижения',
                        ),
                        value: demoProgress,
                        contentPadding: EdgeInsets.zero,
                        controlAffinity: ListTileControlAffinity.leading,
                        onChanged: isLoading
                            ? null
                            : (value) =>
                                  setState(() => demoProgress = value ?? false),
                      ),
                    const SizedBox(height: 12),
                    SizedBox(
                      width: double.infinity,
                      height: 52,
                      child: isLoading
                          ? const Center(child: CircularProgressIndicator())
                          : FilledButton(
                              onPressed: _submit,
                              child: Text(
                                isLogin ? 'Войти' : 'Зарегистрироваться',
                              ),
                            ),
                    ),
                    const SizedBox(height: 10),
                    TextButton(
                      onPressed: isLoading
                          ? null
                          : () => setState(() {
                              isLogin = !isLogin;
                              demoProgress = false;
                            }),
                      child: Text(
                        isLogin
                            ? 'Нет аккаунта? Создать'
                            : 'Уже есть аккаунт? Войти',
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
