#!/bin/bash
# 飞牛电视管家 CGI 入口：静态文件直出，/api/* 反代到本机 127.0.0.1:18787
BASE_PATH="/var/apps/tvmanager/target/ui"
if [ ! -f "$BASE_PATH/index.html" ] && [ -n "${SCRIPT_FILENAME:-}" ] && [ -f "$SCRIPT_FILENAME" ]; then
    BASE_PATH="$(cd "$(dirname "$SCRIPT_FILENAME")" && pwd)"
fi
MANIFEST_FILE="/var/apps/tvmanager/manifest"
BACKEND_PORT="18787"
if [ -f "$MANIFEST_FILE" ]; then
    _port=$(grep -E '^service_port[[:space:]]*=' "$MANIFEST_FILE" | awk -F '=' '{print $2}' | tr -d ' \r')
    if [ -n "$_port" ]; then
        BACKEND_PORT="$_port"
    fi
fi
BACKEND_URL="http://127.0.0.1:${BACKEND_PORT}"
URI_NO_QUERY="${REQUEST_URI%%\?*}"
REL_PATH="/"
case "$URI_NO_QUERY" in
    *index.cgi*)
        REL_PATH="${URI_NO_QUERY#*index.cgi}"
        ;;
esac
[ -z "$REL_PATH" ] && REL_PATH="/"
[ "$REL_PATH" = "/" ] && REL_PATH="/index.html"

case "$REL_PATH" in
    /api/*)
        TARGET_URL="${BACKEND_URL}${REL_PATH}"
        [ -n "$QUERY_STRING" ] && TARGET_URL="${TARGET_URL}?${QUERY_STRING}"
        case "$REQUEST_METHOD" in
            POST|PUT)
                POST_DATA=""
                if [ -n "$CONTENT_LENGTH" ] && [ "$CONTENT_LENGTH" -gt 0 ] 2>/dev/null; then
                    POST_DATA=$(dd bs=1 count="$CONTENT_LENGTH" 2>/dev/null)
                fi
                RESPONSE=$(curl -s --max-time 45 -w $'\n%{http_code}' -X "$REQUEST_METHOD" \
                    -H "Content-Type: ${CONTENT_TYPE:-application/json}" \
                    --data-binary "$POST_DATA" \
                    "$TARGET_URL" 2>/dev/null)
                ;;
            DELETE)
                RESPONSE=$(curl -s --max-time 10 -w $'\n%{http_code}' -X DELETE "$TARGET_URL" 2>/dev/null)
                ;;
            *)
                RESPONSE=$(curl -s --max-time 10 -w $'\n%{http_code}' -X GET "$TARGET_URL" 2>/dev/null)
                ;;
        esac
        HTTP_CODE=$(printf '%s' "$RESPONSE" | tail -n 1)
        BODY=$(printf '%s' "$RESPONSE" | sed '$d')
        case "$HTTP_CODE" in
            [1-5][0-9][0-9]) ;;
            *)
                HTTP_CODE=502
                BODY='{"ok":false,"error":"电视管家服务未启动，请到应用中心启动本应用"}'
                ;;
        esac
        echo "Status: $HTTP_CODE"
        echo "Content-Type: application/json; charset=utf-8"
        echo "Cache-Control: no-store"
        echo ""
        printf '%s' "$BODY"
        exit 0
        ;;
esac

TARGET_FILE="${BASE_PATH}${REL_PATH}"
case "$TARGET_FILE" in
    *..*)
        echo "Status: 400 Bad Request"
        echo "Content-Type: text/plain; charset=utf-8"
        echo ""
        echo "Bad Request"
        exit 0
        ;;
esac
if [ ! -f "$TARGET_FILE" ]; then
    echo "Status: 404 Not Found"
    echo "Content-Type: text/plain; charset=utf-8"
    echo ""
    echo "404 Not Found: ${REL_PATH}"
    exit 0
fi
ext="${TARGET_FILE##*.}"
case "$ext" in
    html|htm) mime="text/html; charset=utf-8" ;;
    css)      mime="text/css; charset=utf-8" ;;
    js)       mime="application/javascript; charset=utf-8" ;;
    json)     mime="application/json; charset=utf-8" ;;
    png)      mime="image/png" ;;
    jpg|jpeg) mime="image/jpeg" ;;
    gif)      mime="image/gif" ;;
    svg)      mime="image/svg+xml" ;;
    ico)      mime="image/x-icon" ;;
    woff2)    mime="font/woff2" ;;
    woff)     mime="font/woff" ;;
    txt|log)  mime="text/plain; charset=utf-8" ;;
    *)        mime="application/octet-stream" ;;
esac
echo "Content-Type: $mime"
case "$ext" in
    html|htm|css|js) echo "Cache-Control: no-cache" ;;
esac
echo ""
cat "$TARGET_FILE"