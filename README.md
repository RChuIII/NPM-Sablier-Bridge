# NPM-Sablier-Bridge

Simple program that lets [nginx proxy manager](https://github.com/NginxProxyManager/nginx-proxy-manager) start docker containers managed by [Sablier](https://github.com/sablierapp/sablier).

Just add a custom configuration to each NPM proxy host:

```
proxy_intercept_errors on;
error_page 502 503 504 = /_wake;
location = /_wake {
    proxy_pass http://[ip address of the container host]:8080/wake;

    proxy_http_version 1.1;

    proxy_set_header Host $host;
    proxy_set_header X-Original-URI $request_uri;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;

    proxy_pass_request_body off;
    proxy_set_header Content-Length "";

    proxy_connect_timeout 5s;
    proxy_read_timeout 5s;
}
```