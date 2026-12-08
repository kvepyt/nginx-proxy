# Общий вход в OpenCode и ZeroClaw на Debian 13

Для двух пользователей, одного Docker Engine и существующего контейнера nginx-proxy. Портал работает на стандартном порту HTTPS 443. На странице пользователь вводит логин и пароль портала и выбирает агента. NGINX отдаёт приложения в корне четырёх отдельных DNS-имён. Это сохраняет абсолютные пути, WebSocket, потоковые ответы и разделяет данные сайтов в браузере.

## 1. Сверьте текущее размещение

На Debian выполните от администратора с доступом к Docker:

```bash
docker ps --format 'table {{.Names}}\t{{.Ports}}'
docker inspect -f '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' nginx-proxy
for c in duser-opencode duser-zeroclaw muser-opencode muser-zeroclaw; do
  docker inspect -f '{{.Name}} {{json .NetworkSettings.Networks}} {{json .HostConfig.PortBindings}}' "$c"
done
```

Далее предполагается каталог старого прокси /opt/nginx-proxy. Используйте фактический путь из вывода. Подготовьте архив на сервере и распакуйте его из каталога старого прокси командой `sudo unzip /путь/к/agent-portal.zip`. Файлы попадут в новый подкаталог gateway. Старые файлы NGINX понадобятся для отката.

Проверенные исходники — kvepyt/opencode (ab8b48c) и kvepyt/nginx-proxy (a7ae67f). В первом проект и контейнер жёстко названы duser-opencode, скрипт запуска задаёт порт 4096. В конфигурации старого прокси указано 8080 для всех четырёх контейнеров. Проект ZeroClaw среди файлов opencode отсутствует. Для каждого ZeroClaw определите порт **веб-интерфейса внутри контейнера** по его параметрам запуска, конфигурации gateway и журналу запуска. Например, если внутри есть утилита ss, выполните `docker exec muser-zeroclaw ss -lnt`. Процесс должен слушать на интерфейсе контейнера (например 0.0.0.0). Убедитесь, что ваша сборка отдаёт браузерный интерфейс. Для сборки только с API потребуется совместимый веб-клиент.

## 2. Подготовьте сети и четыре контейнера

```bash
for net in duser-net muser-net; do
  docker network inspect "$net" >/dev/null 2>&1 || docker network create "$net"
done
```

В домашнем каталоге каждого владельца измените **существующий** Compose-файл агента. Для OpenCode у duser итоговые сетевые поля выглядят так (фрагмент, остальные поля исходного сервиса сохраняются):

```yaml
name: duser-opencode
services:
  opencode:
    container_name: duser-opencode
    networks: [owner]
networks:
  owner:
    external: true
    name: duser-net
```

У muser замените обе строки duser-opencode на muser-opencode и duser-net на muser-net. Уберите прежнее подключение gateway/proxy-net. Сохраните локальные ./workspace, ./state, ./secrets и UID/GID соответствующего владельца. В уже работающем проекте предварительно сравните его Compose-имя с меткой com.docker.compose.project на контейнере. При смене имени старый контейнер может продолжить работу под старым проектом. Остановите его по прежнему Compose-файлу перед переименованием, сохранив тома и данные.

Для ZeroClaw примените те же сетевые поля к реальному сервису, сохранив его запуск, конфигурацию и хранилища. Ожидаемые имена — duser-zeroclaw и muser-zeroclaw. Для составного проекта оставьте сети приватных зависимостей этого же владельца. У агентов уберите публикации ports и режим network_mode: host. Старый scripts/setup.sh из nginx-proxy снова соединяет агентов общей сетью, его не запускайте.

В каталоге каждого изменённого проекта выполните `docker compose config --quiet && docker compose up -d`. Сверьте результат командами шага 1. Проверьте владельцев всех контейнеров в каждой сети:

```bash
for net in duser-net muser-net; do
  docker network inspect -f '{{range .Containers}}{{println .Name}}{{end}}' "$net"
done
```

Здесь разграничивается доступ через браузер. Пользователь с правами root, доступом к Docker socket либо членством в группе docker может управлять чужими контейнерами на том же Docker Engine. Для разграничения также и локальных администраторов нужны отдельные rootless Docker Engine либо ВМ.

## 3. Настройте DNS и сертификат

Пример базового адреса — agents.example.org. Создайте пять записей A (либо соответствующие записи внутреннего DNS) на адрес Debian:

| Имя | Назначение |
|---|---|
| agents.example.org | форма входа |
| duser-opencode.agents.example.org | OpenCode duser |
| duser-zeroclaw.agents.example.org | ZeroClaw duser |
| muser-opencode.agents.example.org | OpenCode muser |
| muser-zeroclaw.agents.example.org | ZeroClaw muser |

Можно использовать запись портала и wildcard для поддоменов. Для теста вместо DNS можно внести все пять имён в файл hosts **на клиентской машине**. Сертификат должен покрывать базовое имя и *.agents.example.org либо все пять имён в SAN. Поместите полную цепочку в /opt/nginx-proxy/nginx/ssl/fullchain.pem, соответствующий закрытый ключ в privkey.pem. Для внутреннего УЦ установите его корневой сертификат на клиентах. Если используете символические ссылки на сертификаты, убедитесь, что их цели доступны внутри монтируемого каталога. Ключ должен быть доступен администратору и NGINX.

## 4. Подготовьте вход и проверьте NGINX до переключения

Понадобятся Python 3, unzip и Docker Compose. Дальнейшие команды выполняются в административной оболочке. Введите два фактических порта ZeroClaw.

```bash
sudo -i
cd /opt/nginx-proxy/gateway
read -rp 'DNS-имя портала: ' domain
read -rp 'Внутренний порт ZeroClaw duser: ' dk_port
read -rp 'Внутренний порт ZeroClaw muser: ' ma_port
python3 render.py "$domain" --duser-zeroclaw "$dk_port" --muser-zeroclaw "$ma_port"
mkdir -p conf.d
mv gateway.conf conf.d/gateway.conf
python3 portal.py init
docker compose -p agent-portal config --quiet
docker compose -p agent-portal build portal
docker compose -p agent-portal run --rm --no-deps nginx-proxy nginx -t
```

Инициализация запрашивает два отдельных пароля портала без отображения ввода. Хеши с индивидуальной солью и ключ подписи находятся в accounts.json (0600). Копируйте его только как секрет. Пароли Debian, ключи LLM и пароль OpenCode в форму портала вводить не требуется. Для полной смены учётных данных переместите accounts.json в защищённую резервную копию, снова выполните init и пересоздайте контейнер portal. Это отзывает ранее подписанные сессии.

## 5. Переключите существующий шлюз

На время смены контейнера доступ через прокси прервётся. Из каталога gateway:

```bash
(cd .. && docker compose -f docker-compose.yml stop nginx-proxy)
(cd .. && docker compose -f docker-compose.yml rm -f nginx-proxy)
docker compose -p agent-portal up -d
docker compose -p agent-portal ps
docker compose -p agent-portal exec nginx-proxy nginx -t
```

Удаляется только остановленный контейнер старого прокси. Его конфигурация, ключи и данные приложений остаются на диске. Используйте эту последовательность, только если шаг 1 подтвердил именно этот исходный проект. Для отката:

```bash
docker compose -p agent-portal down
(cd .. && docker compose -f docker-compose.yml up -d nginx-proxy)
```

Откат возвращает и прежнюю маршрутизацию без проверки владельца.

## 6. Проверьте доступ обоих пользователей

1. Откройте https://agents.example.org/ (здесь и далее замените домен). Введите duser, его пароль портала и выберите OpenCode. После входа адрес должен стать duser-opencode.agents.example.org. Откройте рабочий каталог и отправьте тестовое сообщение. Если OpenCode запросил собственный вход, используйте его штатные учётные данные или сопряжение для этого же экземпляра. Для версии из репозитория пароль берётся из secrets/web_password владельца. Ссылку сопряжения открывайте через HTTPS-имя именно этого агента с сохранением пути и параметров.
2. В том же браузере вручную откройте muser-opencode.agents.example.org. Если muser раньше не входила в этом профиле браузера, должен открыться портал. Попытка войти как muser с паролем duser завершается 403. Даже вручную переданная cookie duser не пройдёт проверку на хосте muser.
3. Вернитесь на портал, выберите ZeroClaw. При запросе сопряжения используйте данные именно этого экземпляра. Убедитесь, что загрузился интерфейс и пришёл ответ в чате. Проверьте обе программы под muser в отдельном профиле браузера.
4. Для выхода откройте /_gateway/logout на адресе текущего агента и нажмите «Выйти из агента». У каждого агента своя cookie сроком на восемь часов. Выход удаляет её в текущем браузере. На общем компьютере завершите обе сессии либо закройте приватный профиль.
5. Проверьте старый HTTP-маршрут и прямые порты с клиентской машины. HTTP-запрос должен вернуть перенаправление на портал, доступ к IP Debian по прежним опубликованным портам агентов должен быть закрыт.

```bash
curl -I http://agents.example.org/muser/opencode/
curl -I https://muser-opencode.agents.example.org/
curl -I https://agents.example.org/
```

Для трёх запросов ожидаются соответственно 308, 303 и 200. Если 502 возникает после входа, проверьте имена, сети, порт и слушающий интерфейс. Пример диагностики из NGINX:

```bash
docker compose -p agent-portal logs --tail=80 portal nginx-proxy
docker compose -p agent-portal exec nginx-proxy wget -S -O /dev/null http://duser-opencode:4096/
```

Ответ приложения 401 при таком внутреннем тесте означает, что NGINX достигает OpenCode и действует собственная защита агента. Ошибка разрешения имени, отказ соединения и ответ API без HTML требуют разных исправлений: соответственно проверить сеть/имя, порт/адрес прослушивания или наличие веб-интерфейса.
