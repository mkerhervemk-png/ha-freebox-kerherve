# Freebox Kerherve pour Home Assistant

Ce dépôt documente la configuration de l’intégration **Freebox** incluse dans Home Assistant. Elle permet notamment de suivre les débits, les températures et les appareils connectés. Les entités disponibles dépendent du modèle.

## Connecter la Freebox

1. Dans Freebox OS, autorise les nouvelles demandes d’association, puis suis les prérequis de la [documentation Freebox de Home Assistant](https://www.home-assistant.io/integrations/freebox/#initial-setup).
2. Dans Home Assistant, ouvre **Paramètres → Appareils et services**. Configure la Freebox si elle a été détectée. Sinon, choisis **Ajouter une intégration → Freebox**.
3. Depuis le réseau local, essaie `mafreebox.freebox.fr` sur le port `443` si l’assistant demande une adresse. Vérifie que Home Assistant peut joindre la box.
4. Valide la demande d’association sur la façade de la Freebox. Une fois l’ajout terminé, ouvre l’intégration pour consulter les entités détectées.

## Dépannage

- Si la demande d’association n’apparaît pas sur la box, vérifie le réglage d’association dans Freebox OS et recommence l’ajout.
- Si l’adresse locale ne répond pas, vérifie le réseau de Home Assistant et consulte les paramètres de connexion dans la [documentation officielle](https://www.home-assistant.io/integrations/freebox/#configuration).
- Pour utiliser la commande Wi-Fi ou redémarrer la box depuis Home Assistant, autorise la modification des réglages dans **Freebox OS → Paramètres de la Freebox → Gestion des accès → Applications**.
