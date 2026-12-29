# Ultimate 1.0.0 — feuille de route consolidée

Cette version regroupe les jalons 0.4.2 à 0.8.0 en une livraison 1.0.0 afin de
limiter les exécutions CI et les redémarrages. Chaque jalon est vérifiable dans
les tests ; il n'y a pas de versions intermédiaires publiées. Base : 0.4.1.
Le périmètre est celui de l'API publique et des fonctions v8 historiques ;
la version 1.0.0 est une consolidation du périmètre documenté, pas une
certification de parité complète Freebox OS.

| Jalon | Livraison | Limites |
|---|---|---|
| 0.4.2 compatibilité | classification des échecs API, appels SDK historiques lorsqu'ils existent, projections AP/planification/hosts, distinction vide/inaccessible | les droits et endpoints absents ne sont pas contournés ; les retours varient suivant firmware |
| 0.5.0 réseau et famille | édition nom/type LAN, baux réservés (commentaire/IP/création avec vérifications), calendrier Wi-Fi graphique et édition de créneaux, canal auto, profils (création, affectation, forçage, temporisation) | pas d'édition du planning parental v8 non documenté ; pas de WAN/IPv6, mot de passe, suppression de bail ni ouverture de ports |
| 0.6.0 NAS, média, téléphone | dossier, renommage, copie et déplacement d'un fichier sans écrasement demandé, journal et contacts détaillés, marquage d'un appel, création/renommage de contact | TV/PVR reste consultation selon modèle ; pas de streaming NAS, suppression, formatage, publication de fichiers, édition de numéros |
| 0.7.0 commandes sûres | 24 opérations dans un catalogue fermé, double consentement + option pour perturbations ; désactivation DMZ/redirection/UPnP/FTP anonyme, reboot individuel | verrou local ADRIA et arrêt d'urgence, pas d'appel direct au moteur Guardian ; écriture via panneau manuel uniquement |
| 0.8.0 diagnostic | historique RRD borné pour réseau/température/DSL/switch, diagnostic local déterministe, capteur de santé opt-in, journal volatil des 100 dernières exécutions sans payload | pas de modèle IA ajouté, pas de transmission cloud, pas d'écriture pilotée par ADRIA, historique RRD expérimental |
| 1.0.0 consolidation | 69 sections de lecture, neuf domaines, panneau mobile, traductions d'options FR/EN, suite de tests élargie, identité/session et entités anciennes inchangées | validation indépendante HACS/Hassfest/HA/Chromium et essai réel requis ; catalogue HACS officiel soumis à revue externe |

## Ce qui reste volontairement indisponible

- Les appels non publics, les variantes internes non vérifiées et les opérations
  qui ne sont pas exposées par la Freebox concernée ne sont pas reconstruits
  par rétro-ingénierie. Référence : [index public](https://dev.freebox.fr/sdk/os/).
- En particulier, [PVR](https://dev.freebox.fr/sdk/os/pvr/) est annoncé comme
  instable et interne : aucune nouvelle programmation/édition/suppression TV.
- Configuration des comptes VPN, mots de passe, autorisations, DDNS, WAN,
  routeur/bridge, paramètres IP globaux, création de redirections entrantes,
  restauration usine, RAID, formatage, effacement ou exposition publique de
  fichiers sont exclus de ce panneau.
- Les API de Player, le contrôle OQEE/Android TV et les fonctionnalités opérateur
  ne sont pas garanties : les commandes historiques restent en place.
- Les actions avancées dont les contrats varient (profils v8, RRD, baux DHCP)
  exigent une lecture fraîche ; si le format est inconnu, elles doivent échouer
  sans écriture. Une réussite simulée ne valide pas le firmware réel.

## Conditions d'utilisation

Les actions sont présentées dans leur rubrique si la lecture a réussi et si
les options locales l'autorisent. Pour le stockage, ouvrir d'abord le ou les
dossiers cibles ; les chemins sont issus de la liste de la Freebox. Le mode
skip concerne copie/déplacement. Le renommage vérifie les conflits deux fois,
mais l'API ne permet pas de transaction avec verrou externe : ne pas renommer
pendant un transfert ou une modification concurrente.

Le journal en mémoire ne stocke pas de MAC, nom, fichier, IP, utilisateur,
mot de passe ou jeton ; il est perdu au redémarrage. Le capteur optionnel expose
uniquement un résumé et des comptes issus des deux coordinateurs historiques,
pas de nouvel appel réseau. Les actions asynchrones ne sont pas annoncées
comme terminées ; vérifier l'état des tâches depuis le panneau. Un timeout
d'écriture ne doit pas déclencher un nouvel essai automatique.

## Vérification et retour arrière

### Diagnostic des lectures dans Ultimate 1.0.1

Dans **Vue générale → Diagnostic local → Vérifier les lectures API**, le
panneau vérifie à la demande les points d’accès Wi-Fi, les redirections
manuelles, les contacts, les disques, les partitions et la racine du NAS.
Il distingue une réponse sans résultat, une liste vide, un refus de permission,
une réponse au format inattendu et les éléments écartés de l’explorateur.
Le résultat contient des statuts et des comptes.

Si la lecture du répertoire revient sans résultat, un GET avec une limite
d’un contact teste la pagination documentée. Cette page de test ne sert pas
de liste complète. **Analyser l’état** continue à lire les données des
coordinateurs existants.

L’aperçu de **Canal automatique** indique séparément les canaux principal
et secondaire. La commande est déjà appliquée si les deux canaux sont à zéro.

### Validation et déploiement

- Tests unitaires et contrat historique, compilation, schémas HA et
  permissions réelles, smoke Chromium (desktop/mobile, rendu texte, annulation).
- Les jobs HACS et Hassfest restent obligatoires ; aucun échec ignoré.
- Avant déploiement : sauvegarde autorisée, vérifier le commit exact, puis
  installation et redémarrage normal de HA. Vérifier les entités historiques,
  Guardian/Brain, consultation et diagnostic en lecture seule.
- Les écritures nouvelles restent désactivées tant que l'administrateur
  ne les active pas explicitement et ne les teste pas sur des ressources
  non critiques. Ne pas tester un reboot ou une coupure sur un réseau de
  production à l'insu de l'utilisateur.
- Si régression, revenir au commit 0.4.1 depuis Marketplace et redémarrer.
  Aucun format de stockage permanent n'a été ajouté. Une restauration
  intégrale de HA n'est qu'un dernier recours explicitement autorisé.

## Références principales

- [LAN](https://dev.freebox.fr/sdk/os/lan/) · [DHCP](https://dev.freebox.fr/sdk/os/dhcp/)
  · [Wi-Fi](https://dev.freebox.fr/sdk/os/wifi/)
- [Fichiers](https://dev.freebox.fr/sdk/os/fs/) · [Appels](https://dev.freebox.fr/sdk/os/call/)
  · [Contacts](https://dev.freebox.fr/sdk/os/contacts/)
- [NAT](https://dev.freebox.fr/sdk/os/nat/) · [UPnP IGD](https://dev.freebox.fr/sdk/os/igd/)
  · [Système](https://dev.freebox.fr/sdk/os/system/)
- [RRD](https://dev.freebox.fr/sdk/os/rrd/) · [Home Assistant WebSocket](https://developers.home-assistant.io/docs/api/websocket/)
- [HACS — publication](https://www.hacs.xyz/docs/publish/start/)
