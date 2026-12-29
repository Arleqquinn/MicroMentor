import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api_client.dart';

class AuthService {
  static final _instance = AuthService.withApi(ApiClient.instance);
  factory AuthService() => _instance;
  AuthService.withApi(this._api) {
    _api.onUnauthorized = () => unawaited(signOut());
  }

  final ApiClient _api;
  final email = ValueNotifier<String?>(null);

  // Isolate remembered sessions by API origin to avoid reusing credentials
  // when the application is reconfigured for another server.
  String get _key => 'micromentor.session.${_api.baseUrl}';

  Future<void> restore() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      _api.token = prefs.getString(_key);
      if (_api.token == null) return;
      final profile = await _api.request('GET', '/me');
      email.value = profile['email'] as String;
    } catch (_) {
      // Only a 401 invalidates the stored session on a failed restore.
      _api.token = null;
    }
  }

  Future<String?> authenticate(
    String address,
    String password, {
    required bool login,
    required bool remember,
    bool demoProgress = false,
  }) async {
    try {
      final result = await _api
          .request('POST', login ? '/auth/login' : '/auth/register', {
            'email': address.trim(),
            'password': password,
            if (!login && demoProgress) 'demoProgress': true,
          });
      final token = result['token'] as String;
      final userEmail = result['user']['email'] as String;
      try {
        final prefs = await SharedPreferences.getInstance();
        if (remember) {
          await prefs.setString(_key, token);
        } else {
          await prefs.remove(_key);
        }
      } catch (_) {
        // Storage can be unavailable in a private browser window.
      }
      _api.token = token;
      email.value = userEmail;
      return null;
    } on ApiError catch (e) {
      return e.message;
    } catch (_) {
      return 'Не удалось войти. Проверьте подключение и повторите попытку.';
    }
  }

  Future<void> signOut() async {
    _api.token = null;
    email.value = null;
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.remove(_key);
    } catch (_) {
      // The in-memory session has already ended.
    }
  }
}
