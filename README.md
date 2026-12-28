# Freebox Kerherve pour Home Assistant

Intégration personnalisée qui **complète** l'intégration Freebox officielle (débits, températures, Wi-Fi général, appels manqués et redémarrage restent dans l'officielle). Elle ajoute les fonctions suivantes, dans les limites du modèle, du firmware et des permissions :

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

## Freebox Kerherve Ultimate (1.0.0)

Un panneau administrateur **Freebox Ultimate** dans la barre latérale Home Assistant
regroupe les informations locales de 9 grandes rubriques : système, réseau/DHCP,
Wi-Fi, famille, sécurité/VPN, stockage, téléchargements, média et téléphonie.
La consultation s'effectue à la demande sans ajouter de polling en arrière-plan.
La prise en charge varie selon le modèle, le firmware et les permissions.

Les entités et services historiques sont conservés. Ultimate ajoute 69 sections
de consultation, un calendrier Wi-Fi graphique, l'historique Freebox RRD
(selon firmware), un diagnostic local et 24 nouvelles familles de commandes
manuelles. Le capteur Diagnostic Ultimate est facultatif, désactivé par défaut ;
il recycle les données déjà collectées.

### Commandes manuelles opt-in

- Les trois options d'Ultimate sont désactivées par défaut pour une nouvelle
  installation. Les choix historiques sont conservés lors d'une mise à jour.
- Les commandes avancées requièrent à la fois l'option historique et l'option
  avancée ; les actions susceptibles de perturber un service requièrent la
  troisième option. Un compte administrateur humain, l'arrêt d'urgence ADRIA
  exactement à `off` et, s'il existe, le Brain à `on` sont nécessaires.
- Chaque commande est prévisualisée, confirmée individuellement (60 s) et
  revérifiée juste avant son émission ; elle n'est jamais exécutée automatiquement
  par le panneau. Le résultat est vérifié quand l'API le permet.
- La copie/déplacement utilise le mode de conflit « skip ». Une opération
  asynchrone mise en file d'attente n'est pas assimilée à un succès final.
- Les appels et contacts détaillés sont visibles uniquement aux administrateurs
  Home Assistant. Aucun jeton, mot de passe Wi-Fi, secret VPN, ni contenu de
  fichier n'est envoyé au navigateur par ces nouvelles vues.

Ultimate offre un garde-fou local complémentaire ; il ne remplace ni ne modifie
Guardian. Pour les anciennes commandes, le comportement reste inchangé.
Le panneau ne doit pas être piloté avec un compte administrateur partagé avec
une IA. Le diagnostic optionnel peut être exploité en lecture par ADRIA sans
ajouter d'API d'écriture.

L'intégration ne prétend pas reproduire l'interface propriétaire Freebox OS ni
les fonctionnalités non publiées ou indisponibles sur une offre. Les fonctions
de sécurité irréversibles, réinitialisation usine, formatage, suppressions,
modifications des secrets ou ouverture de ports restent hors du périmètre.

Voir [feuille de route et validation 1.0.0](docs/ULTIMATE_1.0.md) et
[l'audit de couverture initial](docs/ULTIMATE_AUDIT.md). Les tests simulés ne
remplacent pas une validation du modèle réel. Une CI HACS verte ne signifie
pas que le dépôt est déjà dans le catalogue officiel.
