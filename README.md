# nginx-sec-dashboard

Dashboard lecture seule : logs NPMplus (trafic, erreurs, scans) + décisions CrowdSec actives.
Aucune dépendance Python, une seule image.

## Démarrage

```bash
cp .env.example .env          # puis remplir CROWDSEC_BOUNCER_KEY et DASH_PASSWORD
docker exec crowdsec cscli bouncers add dashboard -o raw   # copier la clé dans .env
docker compose up -d --build
curl -s http://127.0.0.1:8088/api/health
```

Ouvrir `http://127.0.0.1:8088` (ou via NPMplus avec une access list).

## Logs NPMplus

Le dashboard lit les mêmes logs que CrowdSec : le volume `npm_data`, sous-dossier `nginx/logs`, en lecture seule. Le sous-dossier est réglable dans `.env` (`NPM_LOGS_SUBPATH`).

Tous les paramètres sont dans `.env` (voir `.env.example`). `docker compose config` signale tout paramètre obligatoire manquant.

## Vérifier le format des logs

Le parseur suppose un format « combined » (IP, `[date]`, `"METHODE /chemin"`, statut).
Regarde une ligne réelle :

```bash
tail -n 2 /opt/npmplus/nginx/logs/*.log
```

Si le compteur `lines_parsed` reste à 0 sur `/api/summary`, adapte `LINE_RE` dans `app/server.py`.

## Points de sécurité

- Les logs sont des données non fiables (un attaquant contrôle le chemin et l'user-agent) : le front n'utilise que `textContent`.
- Le conteneur tourne en utilisateur non root, système de fichiers en lecture seule, sans capacités Linux.
- Le port est lié à `127.0.0.1`. Expose-le via NPMplus avec une access list et l'authentification intégrée.
- Le dashboard n'écrit ni dans CrowdSec ni dans les logs.

## Pistes pour la suite

1. **Alertes** : webhook (ntfy, Discord, Telegram) quand une IP dépasse N erreurs ou atteint un scénario CrowdSec.
2. **Blocage manuel** : bouton « bannir » qui appelle `cscli decisions add` via une clé à part, à désactiver par défaut.
3. **Historique** : stocker les résumés dans SQLite pour garder les tendances après redémarrage (GoAccess perd son historique à chaque redémarrage).
4. **Géolocalisation** : ajouter GeoLite2 (MaxMind) pour voir le pays des IP.
5. **Métriques** : exposer les compteurs à Prometheus pour Grafana, si tu veux un tableau plus poussé.

## Page Géo (MaxMind GeoLite2)

La page `/geo` affiche les pays, les villes et les IP les plus actives. Elle lit une base locale, jamais de requête vers un service externe.

1. Crée un compte gratuit sur maxmind.com et télécharge `GeoLite2-City` au format MMDB (une clé de licence est requise).
2. Place le fichier `GeoLite2-City.mmdb` dans le dossier `geoip/` à côté du `docker-compose.yml` (ou change `GEOIP_DIR` dans `.env`).
3. Redéploie. Sans la base, la page Géo affiche un message et le reste du dashboard fonctionne.

Le dossier `geoip/` et les `.mmdb` ne doivent pas être commités (voir `.gitignore`).

Alternative sans compte : DB-IP Lite (licence CC BY 4.0, mise à jour mensuelle). Télécharge `dbip-city-lite-AAAA-MM.mmdb.gz` sur download.db-ip.com, décompresse-le dans `geoip/` et règle `GEOIP_DB` sur son chemin. La mention de licence s'adapte à la base.
