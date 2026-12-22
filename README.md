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

## Page Géo (DB-IP Lite, téléchargement automatique)

La page `/geo` et la localisation des IP utilisent la base DB-IP Lite (licence CC BY 4.0). Pas de compte ni de clé : au démarrage, le dashboard télécharge le fichier dans `geoip/` (variable `GEOIP_DB`), puis le met à jour si le fichier a plus de 31 jours.

- Désactiver le téléchargement : `GEOIP_AUTO=0`. Dans ce cas, place toi-même une base MMDB au chemin `GEOIP_DB`.
- Le téléchargement est contrôlé : fichier temporaire, validation de la base, puis remplacement atomique. Une base invalide ne remplace jamais la base existante.
- La base est écrite dans `goaccess/geoip/` du volume `npm_data`, le même dossier que NPMplus lit (`/data/goaccess/geoip/`). Le dossier doit exister. Rien n'est commité (voir `.gitignore`).
- Après une mise à jour mensuelle, recharge NPMplus pour qu'il prenne la nouvelle base.
- Si le téléchargement échoue, la page Géo affiche la cause.
