# Freebox Kerherve pour Home Assistant

Intégration personnalisée qui **complète** l'intégration Freebox officielle (débits, Wi-Fi, appels, redémarrage restent dans l'officielle).
Elle ajoute un interrupteur **« Accès Internet »** par appareil choisi, via le contrôle parental de la Freebox :

- **ON** : Internet autorisé.
- **OFF** : Internet coupé par la Freebox (règle de contrôle parental forcée sur « refusé »).
- Les règles créées par Home Assistant portent la description « HA Kerherve — … » et sont supprimées quand on rend l'accès.
  Une règle faite à la main dans Freebox OS n'est jamais supprimée : HA retire seulement le forçage et la règle reprend son planning.

L'interrupteur se range dans l'appareil déjà créé par la Freebox officielle (même adresse MAC), par exemple `switch.pc_fix_iwan_acces_internet`.

## Installation

1. Marketplace (ex-HACS) → ⋮ → Dépôts personnalisés → `https://github.com/mkerhervemk-png/ha-freebox-kerherve`, catégorie **Intégration** → Télécharger.
2. Redémarrer Home Assistant.
3. Paramètres → Appareils et services → Ajouter une intégration → **Freebox Kerherve**.
4. Garder `mafreebox.freebox.fr` / `443`, cliquer **Valider**, puis appuyer sur **✓** en façade de la Freebox dans les 2 minutes.
5. Cocher les appareils à contrôler (modifiable ensuite dans **Configurer**).
6. **Freebox OS → Paramètres de la Freebox → Gestion des accès → Applications → Home Assistant Kerherve** : cocher **« Modification des réglages du contrôle parental »**.

## Dépannage

- Interrupteurs indisponibles avec « Droit contrôle parental manquant » dans le journal : refaire l'étape 6.
- Appareil absent de la liste : il doit avoir été vu au moins une fois par la Freebox (allumé et connecté).
