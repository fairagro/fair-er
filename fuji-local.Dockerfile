FROM ghcr.io/pangaea-data-publisher/fuji:3.5.0

# Das offizelle Dockerfile installiert default-jre-headless und entfernt es
# sofort wieder -> Apache Tika (Java) funktioniert nicht. Hier nachinstallieren.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends default-jre-headless \
    && rm -rf /var/lib/apt/lists/*

# Der FUJI-API-Key (Basic-Auth) kommt aus config/users.py. Das Basis-Image
# enthält nur den Connexion-Platzhalter "marvel"/"wonderwoman".
# Demo-Instanz: eigenes Demo-User-Paar setzen (zueinander passend mit
# FUJI_USERNAME/FUJI_PASSWORD in .env.demo, USE_FUJI_AUTH=true).
# In Produktion durch echte, nicht geteilte Credentials ersetzen.
RUN printf '%s\n' \
        '# Demo user for the local FUJI instance (see .env.demo)' \
        'fuji_users = {"fairer": "fuji-demo-local"}' \
        > /usr/src/app/fuji_server/config/users.py
