#!/bin/bash
# Скрипт для добавления нового пользователя

if [ -z "$1" ]; then
    echo "Использование: $0 <username>"
    echo "Пример: $0 user3"
    exit 1
fi

USERNAME=$1
echo "➕ Добавление пользователя: $USERNAME"

# Создание сети
docker network create ${USERNAME}-net 2>/dev/null || echo "Сеть уже существует"

# Добавление в docker-compose.yml (инструкция)
echo ""
echo "📝 Добавьте в docker-compose.yml:"
echo "  networks:"
echo "    - ${USERNAME}-net"
echo ""
echo "  networks:"
echo "    ${USERNAME}-net:"
echo "      external: true"
echo "      name: ${USERNAME}-net"

# Добавление в proxy.conf
echo ""
echo "📝 Добавьте в nginx/conf.d/proxy.conf новые location блоки:"
echo ""
cat << EOF
    # ${USERNAME^^} + OPENCODE
    location ~ ^/${USERNAME}/opencode(/|\$) {
        proxy_pass http://${USERNAME}-opencode:8080/;
        include /etc/nginx/conf.d/_proxy_params.inc;
        set \$target_user "${USERNAME}";
        set \$target_agent "opencode";
        add_header X-User "${USERNAME}" always;
        add_header X-Agent "opencode" always;
    }

    # ${USERNAME^^} + ZEROCLAW
    location ~ ^/${USERNAME}/zeroclaw(/|\$) {
        proxy_pass http://${USERNAME}-zeroclaw:8080/;
        include /etc/nginx/conf.d/_proxy_params.inc;
        set \$target_user "${USERNAME}";
        set \$target_agent "zeroclaw";
        add_header X-User "${USERNAME}" always;
        add_header X-Agent "zeroclaw" always;
    }
EOF

echo ""
echo "🔄 Перезапустите NGINX: docker compose restart"