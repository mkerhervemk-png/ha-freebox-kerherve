# Freebox Kerherve pour Home Assistant

Intégration personnalisée qui **complète** l'intégration Freebox officielle (débits, températures, Wi-Fi général, appels manqués et redémarrage restent dans l'officielle). Elle ajoute tout ce que l'API Freebox OS permet en plus :

| Domaine | Entités / services |
|---|---|
| Appareils suivis (au choix) | `device_tracker` **Présence réseau** (actif tout de suite), interrupteur **Accès Internet** (contrôle parental), bouton **Allumer à distance** (Wake-on-LAN, désactivé par défaut) |
| Réseau | capteur **Appareils connectés** (liste en attribut), événement `freebox_kerherve_nouvel_appareil` (mac, nom, fabricant) |
| Wi-Fi | capteur **Appareils en Wi-Fi** (par bande), interrupteur **Planning Wi-Fi**, bouton **Associer en WPS**, service `freebox_kerherve.wifi_invite` (clé invité temporaire, renvoie la clé), capteur **Clés Wi-Fi invité** |
| Freebox Player | lecteur média : chaînes par nom (« Gulli »), volume, muet, lecture/pause ; services `freebox_kerherve.chaine` et `freebox_kerherve.ouvrir_url` |
| Box (Ultra) | interrupteur **Bandeau LED**, luminosité écran et bandeau, **Animation du bandeau** |
| Partages et pare-feu | interrupteurs **Samba**, **FTP**, **UPnP**, **DMZ**, une par **redirection de port** |
| Connexion | état, IPv4 publique, type (FTTH), débits max |
| Téléphone | bouton **Marquer les appels comme lus** |
| Téléchargements | téléchargements actifs, débit, service `freebox_kerherve.telecharger` |

Accès Internet : **ON** = autorisé, **OFF** = coupé par la Freebox. Les règles créées par Home Assistant portent la description « HA Kerherve — … » et sont supprimées quand on rend l'accès ; une règle faite à la main dans Freebox OS n'est jamais supprimée (HA retire seulement le forçage).

Les entités par appareil se rangent dans l'appareil déjà créé par la Freebox officielle (même adresse MAC), par exemple `switch.pc_fix_iwan_acces_internet`. Une fonction que la box ou les droits de l'application ne permettent pas n'est simplement pas créée.

## Installation

1. Marketplace (ex-HACS) → ⋮ → Dépôts personnalisés → `https://github.com/mkerhervemk-png/ha-freebox-kerherve`, catégorie **Intégration** → Télécharger.
2. Redémarrer Home Assistant.
3. Paramètres → Appareils et services → Ajouter une intégration → **Freebox Kerherve**.
4. Garder `mafreebox.freebox.fr` / `443`, cliquer **Valider**, puis appuyer sur **✓** en façade de la Freebox dans les 2 minutes.
5. Cocher les appareils à suivre (modifiable ensuite dans **Configurer**).
6. **Freebox OS → Paramètres de la Freebox → Gestion des accès → Applications → Home Assistant Kerherve** : cocher tous les droits : **contrôle parental**, **modification des réglages de la Freebox**, **contrôle du Freebox Player**, **accès aux appels**, **gestionnaire de téléchargements**. Puis recharger l'intégration.

## Dépannage

- Interrupteurs indisponibles avec « Droit contrôle parental manquant » dans le journal : refaire l'étape 6.
- Appareil absent de la liste : il doit avoir été vu au moins une fois par la Freebox (allumé et connecté).

## Licence

Le code de ce projet est distribué sous la licence [Apache 2.0](LICENSE).

## Freebox Kerherve Ultimate (0.4.0 candidat)

Un panneau administrateur **Freebox Ultimate** dans la barre latérale Home Assistant
regroupe les informations locales de 9 grandes rubriques : système, réseau/DHCP,
Wi-Fi, famille, sécurité/VPN, stockage, téléchargements, média et téléphonie.
La consultation s'effectue à la demande sans ajouter de polling en arrière-plan.
La prise en charge varie selon le modèle, le firmware et les permissions.

Les entités et services historiques sont conservés. Les nouvelles commandes
manuelles de pause/reprise/priorité de téléchargement sont verrouillées par défaut.
Elles nécessitent l'activation dans les options, un compte administrateur, un
arrêt d'urgence ADRIA à l'état `off` et une confirmation unique. Sans ADRIA, la
consultation reste disponible. L'intégration ne modifie pas Guardian.

Les opérations non documentées/irréversibles, les credentials et les fonctions
réseau sensibles ne sont pas exposés par Ultimate. Voir
[l'audit de couverture, les limitations et les étapes de validation](docs/ULTIMATE_AUDIT.md).
Les tests simulés ne remplacent pas une validation du modèle réel.
