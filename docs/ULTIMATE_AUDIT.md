# Freebox Kerherve Ultimate — audit API et lot 0.4.0

## Portée

Inventaire des **familles** de la [documentation publique Freebox OS](https://dev.freebox.fr/sdk/os/), confronté au code historique 0.3.1 (commit `74c2951102bf689e02316542b6ed934f1cab9a08`). L'intégration utilise toujours une session API v8. La documentation publique affiche majoritairement v4 (Wi-Fi v2), donc la disponibilité dépend du serveur, du firmware et des permissions. Aucun essai d'écriture sur une Freebox de production n'a été effectué. Les sections marquées expérimentales ne constituent pas une promesse de compatibilité.

## Matrice de couverture

| Famille API publique | Historique 0.3.1 | Ajout 0.4.0 | Reste / limites |
|---|---|---|---|
| [Connexion WAN, IPv6, xDSL, FTTH, DDNS](https://dev.freebox.fr/sdk/os/connection/) | État, bande passante | État, paramètres, IPv6, diagnostics ligne selon modèle | DDNS non exposé (identifiants), modifications WAN/IPv6 interdites |
| [LAN et découverte](https://dev.freebox.fr/sdk/os/lan/) | Présence, MAC, WoL, événement nouvel appareil | Configuration, hôtes, interfaces | Historique détaillé, renommage et modification réseau |
| [DHCP](https://dev.freebox.fr/sdk/os/dhcp/) | — | Configuration, baux réservés et dynamiques | Ajout/modification/suppression de baux ; risque de perte de réseau |
| [Freeplug](https://dev.freebox.fr/sdk/os/freeplug/) | — | Inventaire CPL et membres | Actions d'association, réinitialisation |
| [Switch Ethernet](https://dev.freebox.fr/sdk/os/switch/) | — | Ports, lien, vitesse, duplex, compteurs par port | Modification vitesse/duplex |
| [Wi-Fi](https://dev.freebox.fr/sdk/os/wifi/) | Stations, clés invités, WPS, planning | Configuration, AP/BSS, stations par AP, voisins (nombre), planning, filtres (nombre) | Clés et configuration radio/ACL non modifiables ; pas d'export des mots de passe |
| [Contrôle parental historique](https://dev.freebox.fr/sdk/os/parental/) et profils v8 | Coupure et restauration Internet par profil | Inventaire des profils et contrôles v8 existants | Règles/plannings/édition profil non ajoutés ; ne pas ressusciter l'ancien contrôle déprécié |
| [NAT, DMZ, redirections, ports entrants](https://dev.freebox.fr/sdk/os/nat/) | Interrupteur DMZ | Inventaire des règles et ports, état DMZ | Aucune nouvelle exposition réseau ou édition de règles |
| [UPnP IGD](https://dev.freebox.fr/sdk/os/igd/) | — | Configuration et redirections existantes | Suppression/activation non ajoutées |
| [VPN serveur](https://dev.freebox.fr/sdk/os/vpn/) | — | Inventaire, nombres de comptes et connexions | Pool, licences/configuration/téléchargement profils non exposés ; aucun secret |
| [VPN client](https://dev.freebox.fr/sdk/os/vpn_client/) | — | État et nombre de configurations | Logs, import profil, édition, activation et credentials non exposés |
| [FTP](https://dev.freebox.fr/sdk/os/ftp/) | Interrupteur FTP | Paramètres non secrets | Écriture de paramètres sensibles non ajoutée |
| [Partage réseau](https://dev.freebox.fr/sdk/os/network_share/) | Interrupteur Samba | État Samba/AFP | Édition authentification/partages non ajoutée |
| [UPnP AV](https://dev.freebox.fr/sdk/os/upnpav/) | Interrupteur | État | Paramétrage non ajouté |
| [Système](https://dev.freebox.fr/sdk/os/system/) | — | Modèle, firmware, uptime, températures | Pas de redémarrage, d'arrêt ou de mise à jour par Ultimate |
| [LCD](https://dev.freebox.fr/sdk/os/lcd/) | Luminosité, LED, animations | Inventaire paramètres non secrets | Édition via entités historiques uniquement |
| [Stockage](https://dev.freebox.fr/sdk/os/storage/) | — | Disques, partitions | Gestion RAID/FS, formatage, réparation, éjection : non ajoutés ; API instable |
| [Fichiers](https://dev.freebox.fr/sdk/os/fs/) | — | Exploration des dossiers listés, tâches fichiers et métadonnées | Pas d'ouverture/téléchargement de contenu, copie, déplacement, suppression, création ni hash |
| [Liens de partage](https://dev.freebox.fr/sdk/os/share/) | — | Métadonnées sans jeton | Publication, suppression, accès URL interdit |
| [Uploads](https://dev.freebox.fr/sdk/os/upload/) | — | État des transferts | Envoi/annulation non ajoutés |
| [Téléchargements](https://dev.freebox.fr/sdk/os/download/) | Ajout URL, capteurs | File, statistiques, fichiers par tâche, trackers sans URL, nombres de pairs/segments/liste noire | Pause/reprise/priorité manuelles ; pas de suppression, ajout torrent/NNTP, modification tracker ou priorité fichier |
| [Flux RSS](https://dev.freebox.fr/sdk/os/download_feeds/) | — | Liste et nombre d'articles par flux, sans URL | Création, édition, règles automatiques |
| [Configuration téléchargements](https://dev.freebox.fr/sdk/os/download_config/) | — | Projection des champs non secrets | Édition des limites, identifiants NNTP et configuration protocole |
| [AirMedia](https://dev.freebox.fr/sdk/os/airmedia/) | Ouverture URL Player (distincte) | Configuration et récepteurs | Envoi AirMedia et mot de passe non exposés |
| [RRD](https://dev.freebox.fr/sdk/os/rrd/) | Capteurs historiques HA | Pas de nouvel appel RRD | Requête POST analytique et sélection des séries à implémenter ; API instable |
| [Téléphonie](https://dev.freebox.fr/sdk/os/call/) | Marquer appels lus | Nombre d'entrées | Numéros, journal détaillé, effacement non exposés |
| [Contacts](https://dev.freebox.fr/sdk/os/contacts/) | — | Nombre de contacts | Données personnelles, CRUD et import/export non exposés |
| [PVR](https://dev.freebox.fr/sdk/os/pvr/) | — | Configuration marges, quota, programmations, enregistrements terminés, supports TV | Planification/édition/suppression/lecture non ajoutées ; disponibilité variable selon offre et matériel |
| Player/chaînes TV (hors index SDK) | Player et service chaîne/URL | Lien entités historiques | OQEE/Android TV et options opérateur non garanties par cette API |
| [Authentification](https://dev.freebox.fr/sdk/os/login/) | Session distincte existante | Réutilisation, sans transfert du jeton au navigateur | Pas de gestion des applications et autorisations |

Cette matrice couvre les familles documentées, **pas** chaque champ ni chaque opération. Les projections sont intentionnellement limitées. Les descriptions sont des familles fonctionnelles, et non une équivalence 100 % Freebox OS.

## Architecture, sécurité, charge

- Panneau Home Assistant `freebox-kerherve-ultimate` réservé aux administrateurs : 9 rubriques, consultation à la demande, sélection de Freebox et de ressources, pagination de 80 éléments. Interface originale, adaptée au mobile, sans CDN.
- Aucune interrogation d'Ultimate en arrière-plan, aucun nouveau capteur récurrent. Accès sérialisés ; timeout 12 secondes par appel. Les coordinateurs 30/300 s historiques sont inchangés. Le serveur Freebox peut retourner une liste entière avant la pagination locale.
- Liste fermée de GET et champs projetés. Aucun chemin arbitraire, aucun retour JSON brut, jeton Freebox, URL de partage ou clé VPN/Wi-Fi. Les noms d'hôtes, profils, fichiers, IP et certaines MAC restent visibles aux administrateurs : ne pas exposer le panneau publiquement.
- Les dossiers ne peuvent être parcourus que s'ils ont été retournés par la Freebox et validés, sans liens ou entrées cachées. Limite de 2048 dossiers mémorisés par session ; recharger l'intégration pour réinitialiser ce cache.
- Activité d'écriture limitée à pause/reprise et priorités d'un téléchargement. Option désactivée par défaut ; compte administrateur humain (hors utilisateur système), arrêt d'urgence `input_boolean.adria_core_arret_urgence` exactement `off`, prévisualisation, validation et jeton à usage unique (60 s) lié au compte et à la box. Relecture de l'identité et de l'état, pas de réessai Ultimate, vérification après. La bibliothèque peut renouveler une session d'authentification expirée.
- Ce verrou est un garde-fou **supplémentaire** et non une implémentation du moteur ADRIA Guardian. Aucun code Guardian, aucun outil ADRIA, aucun nouveau service HA automatisable et aucune autorisation existante ne sont modifiés. Le panneau ne doit pas être piloté avec un credential d'administrateur partagé avec un agent.
- En l'absence de l'arrêt d'urgence, seules les lectures sont possibles. Les commandes historiques sont laissées à l'identique ; les nouvelles protections ne changent pas leur comportement.
- Toute action irréversible ou de sécurité (pare-feu, VPN, mots de passe, formatage, suppression, reboot, changement WAN, etc.) reste hors du lot. Pas de contournement des permissions Freebox.

## Vérifications et déploiement

CI : HACS et Hassfest historiques conservés. Régression : tests unitaires simulés, contrat historique, compilation Python, syntaxe JavaScript, imports et schémas avec HA 2025.1.0, interface Chromium simulée. La branche candidate ne constitue pas un déploiement.

Avant installation sur une machine réelle : CI verte, sauvegarde Home Assistant (configuration et intégration), vérifier les versions installées, tester en lecture seule sur le modèle de Freebox, noter les rubriques inaccessibles, vérifier présence et commandes historiques, mesurer les temps de réponse/CPU. Examiner les permissions Freebox sans les étendre automatiquement. Vérifier l'arrêt d'urgence et les refus sur un téléchargement de test avant d'autoriser les commandes manuelles. Pour annuler, restaurer 0.3.1 depuis la sauvegarde et redémarrer HA. Aucun nouveau format de stockage permanent, aucun changement de l'identité de session ou des IDs historiques.

## Sources techniques

- [Index Freebox OS](https://dev.freebox.fr/sdk/os/) ; avertissements de stabilité et de version.
- [freebox-api](https://github.com/hacf-fr/freebox-api) : transport de session déjà utilisé par 0.3.1.
- [HA Custom Panel](https://developers.home-assistant.io/docs/frontend/custom-ui/custom-panel/) ; [WebSocket API](https://developers.home-assistant.io/docs/api/websocket/).
- [Home Assistant 2025.1.0, panel_custom](https://github.com/home-assistant/core/blob/2025.1.0/homeassistant/components/panel_custom/__init__.py) ; [decorators](https://github.com/home-assistant/core/blob/2025.1.0/homeassistant/components/websocket_api/decorators.py).

## Correctif 0.4.1 — retour de production

Un essai de validation en lecture seule a révélé une variante du format de la planification Wi-Fi : la projection accepte désormais `use_planning`, déjà consommé par l'interrupteur historique, en conservant `enabled`. La projection des compteurs Ethernet accepte en plus les champs documentés `rx_good_bytes`, `rx_good_packets`, `rx_fcs_packets`, `tx_fcs`, etc. Aucune nouvelle commande ni permission. Les autres rubriques non disponibles restent couvertes par un état explicite ; leur compatibilité ne peut pas être déclarée sur ce firmware. Les corrections doivent être vérifiées sur la box après installation.
