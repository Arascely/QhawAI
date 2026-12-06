vcl 4.1;
# Varnish opcional delante del backend (perfil "varnish").
# Regla principal: nunca cachear solicitudes autenticadas (SEG-37).

backend api {
    .host = "backend";
    .port = "8000";
}

sub vcl_recv {
    if (req.method != "GET" && req.method != "HEAD") {
        return (pass);
    }
    if (req.http.Authorization || req.http.X-API-Key || req.http.Cookie) {
        return (pass);
    }
    if (req.url ~ "^/(auth|cuenta|admin|webhooks|dev|reportes)/") {
        return (pass);
    }
    return (hash);
}

sub vcl_backend_response {
    # Se respeta el Cache-Control del origen; "private"/"no-store" nunca se guardan.
    if (beresp.http.Cache-Control ~ "(private|no-store)") {
        set beresp.uncacheable = true;
        return (deliver);
    }
    # Grace: servir contenido algo viejo mientras se revalida (stale-while-revalidate).
    set beresp.grace = 10m;
}

sub vcl_deliver {
    if (obj.hits > 0) {
        set resp.http.X-Cache = "HIT";
    } else {
        set resp.http.X-Cache = "MISS";
    }
}
