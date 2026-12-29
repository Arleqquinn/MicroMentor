FROM ghcr.io/cirruslabs/flutter:3.38.9 AS build
WORKDIR /app
COPY pubspec.yaml pubspec.lock ./
RUN flutter config --enable-web && flutter pub get --enforce-lockfile
COPY lib/ lib/
COPY web/ web/
COPY test/ test/
RUN flutter test --no-pub && flutter build web --release --no-pub --pwa-strategy=none --no-web-resources-cdn --dart-define=API_BASE_URL=/api

FROM nginx:1.28-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/build/web/ /usr/share/nginx/html/
EXPOSE 80
