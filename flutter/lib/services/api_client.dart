import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

class ApiError implements Exception {
  final String message;
  final int? status;

  const ApiError(this.message, [this.status]);

  @override
  String toString() => message;
}

class ApiClient {
  static final instance = ApiClient();
  static const _configured = String.fromEnvironment('API_BASE_URL');

  final String baseUrl;
  final http.Client _http;
  String? token;
  VoidCallback? onUnauthorized;

  ApiClient({String? base, http.Client? client})
    : baseUrl = (base ?? _defaultUrl()).replaceFirst(RegExp(r'/+$'), ''),
      _http = client ?? http.Client();

  static String _defaultUrl() {
    if (kIsWeb) {
      return Uri.base
          .resolve(_configured.isEmpty ? '/api' : _configured)
          .toString();
    }
    if (_configured.isNotEmpty) return _configured;
    return defaultTargetPlatform == TargetPlatform.android
        ? 'http://10.0.2.2:8000'
        : 'http://127.0.0.1:8000';
  }

  Future<dynamic> request(String method, String path, [Object? body]) async {
    final session = token;
    final uri = Uri.parse('$baseUrl$path');
    final request = http.Request(method, uri);
    request.headers['Accept'] = 'application/json';
    if (session != null) request.headers['Authorization'] = 'Bearer $session';
    if (body != null) {
      request.headers['Content-Type'] = 'application/json; charset=utf-8';
      request.body = jsonEncode(body);
    }
    try {
      final response = await _http
          .send(request)
          .then(http.Response.fromStream)
          .timeout(const Duration(seconds: 12));

      final status = response.statusCode;
      if (status == 401 && session != null && token == session) {
        onUnauthorized?.call();
        throw const ApiError('Сессия истекла. Войдите снова.', 401);
      }
      if (status < 200 || status >= 300) {
        throw ApiError(switch (status) {
          401 => 'Проверьте email и пароль.',
          404 => 'Материал не найден.',
          409 => 'Этот email уже зарегистрирован. Попробуйте войти.',
          422 => 'Проверьте введённые данные.',
          429 => 'Слишком много попыток. Повторите позже.',
          _ => 'Сервис временно недоступен. Повторите попытку.',
        }, status);
      }
      if (response.bodyBytes.isEmpty) return null;
      return jsonDecode(utf8.decode(response.bodyBytes));
    } on TimeoutException {
      throw const ApiError('Сервер не ответил. Повторите попытку.');
    } on http.ClientException {
      throw const ApiError('Не удалось подключиться к серверу.');
    } on FormatException {
      throw const ApiError('Сервер вернул некорректные данные.');
    }
  }
}
