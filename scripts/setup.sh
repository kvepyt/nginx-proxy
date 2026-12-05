#!/bin/bash
set -e

echo "=========================================="
echo "  NGINX Proxy Setup for AI Agents"
echo "=========================================="

# Проверка Docker
if ! command -v docker &> /dev/null; then
    echo "❌ Docker не установлен!"
    exit 1
fi

# Проверка сетей пользователей
echo ""
echo "🔍 Проверка Docker-сетей пользователей..."

for net in dkve-net maria-net; do
    if ! docker network inspect $net &>/dev/null; then
        echo "⚠️  Сеть $net не найдена. Создаю..."
        docker network create $net
    else
        echo "✅ Сеть $net существует"
    fi
done

# Проверка контейнеров агентов
echo ""
echo "🔍 Проверка контейнеров агентов..."
for container in dkve-opencode dkve-zeroclaw maria-opencode maria-zeroclaw; do
    if docker ps --format '{{.Names}}' | grep -q "^${container}$"; then
        echo "✅ $container запущен"
        # Подключаем к proxy-net если нужно
        if ! docker inspect $container --format '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' | grep -q "proxy-net"; then
            echo "   → Подключаю $container к proxy-net"
            docker network connect proxy-net $container 2>/dev/null || true
        fi
    else
        echo "⚠️  $container НЕ запущен! Запустите контейнер пользователя."
    fi
done

# Создаём директорию для логов
mkdir -p nginx/logs
chmod 755 nginx/logs

# Проверка конфигурации NGINX
echo ""
echo "🔍 Проверка конфигурации NGINX..."
docker run --rm -v "$(pwd)/nginx/nginx.conf:/etc/nginx/nginx.conf:ro" \
    -v "$(pwd)/nginx/conf.d:/etc/nginx/conf.d:ro" \
    nginx:1.27-alpine nginx -t

if [ $? -eq 0 ]; then
    echo "✅ Конфигурация валидна"
else
    echo "❌ Ошибка в конфигурации!"
    exit 1
fi

# Запуск NGINX
echo ""
echo "🚀 Запуск NGINX proxy..."
docker compose down 2>/dev/null || true
docker compose up -d

echo ""
echo "=========================================="
echo "✅ Установка завершена!"
echo "=========================================="
echo ""
echo "📋 URL для доступа:"
echo "   Главная:   http://$(hostname -I | awk '{print $1}')/"
echo "   Dkve/OpenCode:  http://$(hostname -I | awk '{print $1}')/dkve/opencode/"
echo "   Dkve/ZeroClaw:  http://$(hostname -I | awk '{print $1}')/dkve/zeroclaw/"
echo "   Maria/OpenCode:  http://$(hostname -I | awk '{print $1}')/maria/opencode/"
echo "   Maria/ZeroClaw:  http://$(hostname -I | awk '{print $1}')/maria/zeroclaw/"
echo ""
echo "📊 Логи: docker compose logs -f"
echo "🔧 Статус: docker compose ps"