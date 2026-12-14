# WARP3 Charger pour Home Assistant

*[Deutsch](README.md) · [English](README.en.md) · [Français](README.fr.md) · [Español](README.es.md)*

> **Remarque :** ce texte est une traduction générée par IA de la
> documentation allemande. En cas de doute, la [version allemande](README.md)
> fait foi.

Intégration Home Assistant non officielle pour la borne de recharge
**Tinkerforge WARP3 Charger**. Elle lit l'état de la borne via MQTT et peut
la piloter : mode de charge, courant de charge, limites de charge, plan de
charge Eco, démarrage et arrêt.

Les noms des entités suivent la langue de Home Assistant (anglais, allemand,
français, espagnol). Les textes d'état et les options de sélection sont en
allemand (par exemple « Schnell » = rapide, « Täglich » = quotidien).

## ⚠️ Utilisation à vos risques et périls

Il s'agit d'un projet personnel. Il n'a aucun lien avec Tinkerforge GmbH et
n'est ni soutenu ni vérifié par elle.

* **Aucune garantie, aucune responsabilité.** Le logiciel est fourni sans
  aucune garantie. L'auteur n'est pas responsable des dommages au véhicule,
  à la borne ou à l'installation électrique, des coûts, des valeurs erronées
  ni de leurs conséquences.
* **L'intégration pilote des recharges jusqu'à 22 kW.** Ce n'est pas un
  dispositif de protection. Protection par fusibles, protection des câbles
  et gestion de charge doivent être correctement dimensionnées
  indépendamment de Home Assistant.
* **Elle modifie durablement les réglages de la borne.** Plusieurs
  interrupteurs et curseurs écrivent dans la configuration de la borne
  (mémoire flash), par exemple « Globales Strom-Limit » (limite de courant
  globale), « Power Manager aktiv » ou « Benutzerfreigabe » (autorisation
  utilisateur). Une automatisation qui modifie sans cesse ces valeurs use
  la mémoire.
* **Les autorisations peuvent ouvrir ou bloquer la recharge pour tous.**
  « Benutzerfreigabe », « Lastmanagement-Freigabe » et « Externe Freigabe »
  agissent sur l'autorisation de charge de la borne. Si vous ne savez pas ce
  qu'elles font, ne les modifiez pas.
* **Très peu testé.** L'intégration est conçue pour toutes les variantes
  WARP3 (Smart et Pro, 11 kW et 22 kW), mais n'a été utilisée qu'avec une
  WARP3 Charger Smart 22 kW sans compteur. La prise en charge des bornes
  avec compteur et des modèles 11 kW suit la documentation et n'est testée
  qu'avec des données simulées.
* **Identifiants.** Le nom d'utilisateur et le mot de passe du broker MQTT
  sont stockés non chiffrés dans la configuration de Home Assistant.

Si vous n'êtes pas d'accord, n'installez pas l'intégration.

### Pas d'assistance

Il n'existe aucun droit à de l'aide, à des corrections ou à des évolutions.
Je ne lis les tickets et questions sur GitHub qu'occasionnellement et n'y
réponds pas de manière fiable. Si vous avez besoin de quelque chose, vous
pouvez adapter le code selon la licence.

## Prérequis

* Home Assistant 2025.3 ou plus récent ; l'icône de l'intégration s'affiche
  à partir de 2026.3
* Un broker MQTT sur le réseau (par exemple le module complémentaire
  « Mosquitto broker »)
* Une WARP3 Charger avec l'interface MQTT activée

L'intégration embarque son propre client MQTT. L'intégration MQTT de Home
Assistant n'est ni nécessaire ni utilisée.

### Configurer la borne

Dans l'interface web de la borne, sous **Interfaces → MQTT** :

1. Activer MQTT et saisir l'adresse, le port et les identifiants du broker.
2. Le **préfixe de topic** doit avoir la forme `<préfixe>/<UID>`. La valeur
   par défaut de la borne est `warp3/<UID>`, par exemple `warp3/X1y`. L'UID
   figure dans l'interface web de la borne et sur la plaque signalétique.
3. Pour que Home Assistant puisse piloter la borne, « lecture seule » ne
   doit pas être activé.
4. Enregistrer et redémarrer la borne.

## Installation

En installant, vous confirmez avoir lu la section « Utilisation à vos
risques et périls ».

1. Dans HACS, rechercher « WARP3 Charger » et le télécharger.

   Si HACS ne le trouve pas : ajouter ce dépôt comme dépôt personnalisé de
   type « Intégration », puis le télécharger. Sans HACS : copier le dossier
   `custom_components/warp3_charger` vers
   `<config>/custom_components/warp3_charger`. `<config>` est le dossier qui
   contient `configuration.yaml`.
2. Redémarrer Home Assistant.
3. Paramètres → Appareils et services → Ajouter une intégration →
   « WARP3 Charger ».

| Champ | Signification |
|---|---|
| Name | Nom de l'appareil dans Home Assistant. Les identifiants d'entité en sont dérivés ; avec la valeur par défaut « WARP3 Charger », les tableaux de bord d'exemple fonctionnent sans modification. |
| UID | UID de la borne, deuxième partie du préfixe de topic |
| MQTT Topic Prefix | première partie du préfixe de topic, par défaut `warp3` |
| MQTT Broker Host/IP, Port | adresse du broker |
| Nom d'utilisateur et mot de passe MQTT | seulement si le broker exige une connexion |

Si aucune valeur n'apparaît après 30 secondes, le journal de Home Assistant
contient une indication avec le topic attendu.

**Modifier le broker plus tard :** Paramètres → Appareils et services →
WARP3 Charger → ⋮ → **Reconfigurer**. Si le champ du mot de passe reste
vide, le mot de passe enregistré est conservé.

## Fonctionnalités

| Type | Entités |
|---|---|
| Sélection | mode de charge, mode de charge par défaut, durée de charge par défaut et actuelle, départ du plan de charge Eco |
| Interrupteur | autorisation externe, démarrage automatique, autorisation de gestion de charge, autorisation utilisateur, recharge sur surplus PV, mode Eco, charge triphasée, plan de charge Eco, limite de durée de charge |
| Nombre | limite de courant externe et globale, puissance cible soutirée au réseau, puissance Eco garantie, limites d'énergie, durées de charge, durée du plan de charge Eco |
| Bouton | démarrer la charge, arrêter la charge, lever la limitation externe, désactiver le plan de charge et la limite d'énergie |
| Heure | heure de départ du plan de charge Eco |
| Capteur | état (IEC, contrôleur de charge, contacteur, erreur), mode de charge, puissance et énergie ainsi que puissance, courant et tension par phase (seulement avec compteur), limites de courant, phases, puissance au point de raccordement, surplus PV, limites de charge, sessions de charge, valeurs de diagnostic |

Tant que le broker MQTT est injoignable, toutes les entités sont
« indisponibles ».

### Modes de charge

Les modes de charge proposés dépendent des réglages de la borne (recharge
sur surplus PV, Eco). La sélection dans Home Assistant affiche exactement
les modes signalés par la borne :

| actif sur la borne | modes proposés |
|---|---|
| ni surplus PV ni Eco | Aus (arrêt), Schnell (rapide) |
| surplus PV | Aus, PV, Min+PV, Schnell |
| Eco | Aus, Eco, Eco+Min, Schnell |
| surplus PV et Eco | Aus, PV, Eco+PV, Schnell |

### Conseils d'utilisation

* **Arrêter la charge** ne fonctionne que tant qu'un véhicule est branché.
  Comme interrupteur principal permanent, utiliser le mode « Aus » (arrêt).
* **Limites de courant :** 0 A bloque la charge, sinon au moins 6 A sont
  nécessaires ; les valeurs intermédiaires sont relevées à 6 A. La borne
  supérieure des curseurs est le courant réglé sur la borne (16 A à 11 kW,
  jusqu'à 32 A à 22 kW). La limite globale est enregistrée dans la borne,
  la limite externe non. La limite externe est prévue pour les
  automatisations ; elle n'agit que si « Externe Freigabe » (autorisation
  externe) est activé.
* **Réglages de la borne :** « PV-Überschuss-Laden aktiv », « Eco-Modus
  aktiv », « Ziel Netzbezug », « Garantierte Eco-Leistung » et
  « Standard-Lademodus » écrivent dans la configuration de la borne. La
  documentation ne précise pas si la borne les applique immédiatement ou
  après un redémarrage ; en cas de doute, redémarrer la borne.
* **Charge triphasée** (« 3-phasig laden ») n'agit que si la commutation de
  phases de la borne est réglée sur « commande externe ».
* **Plan de charge Eco actif** ne fait qu'activer ou désactiver le plan de
  charge. Il agit dans un mode de charge Eco. Choisissez le mode sous
  „Lademodus".
* **Seul ce que vous modifiez est écrit.** Si la borne n'a pas encore
  transmis un réglage (p. ex. le plan de charge Eco), Home Assistant signale
  une erreur au lieu d'écrire des valeurs par défaut.
* **Puissance et énergie** ne sont fournies que par une borne avec compteur
  (WARP3 Pro ou ajouté après coup). Des capteurs de puissance, courant et
  tension par phase apparaissent alors aussi. Sur la WARP3 Smart, puissance
  et énergie restent « inconnues » et les capteurs par phase ne sont pas
  créés.
* **Contacteur, défaut DC, entrée d'arrêt, déconnexion CP** lisent les
  signaux du contrôleur de charge selon le brochage WARP3 et WARP4. Sur du
  matériel plus ancien, ils restent « inconnus ».
* **Les commandes qui ne peuvent pas être envoyées** (pas de connexion au
  broker, réglages de la borne pas encore reçus) affichent une erreur dans
  Home Assistant.

## Tableaux de bord

Le dossier [`dashboards`](dashboards) contient deux exemples Lovelace :

* `warp3_dashboard.yaml` : tableau de bord séparé avec une vue complète
* `warp3_ansicht.yaml` : une vue unique à ajouter à un tableau de bord
  existant

Les deux utilisent les identifiants d'entité créés avec le nom d'appareil
« WARP3 Charger » (`sensor.warp3_charger_…`), à savoir les identifiants
allemands. Avec un autre nom, adapter le préfixe par rechercher-remplacer. Si
Home Assistant était réglé sur une autre langue lors de la configuration, les
nouvelles entités portent des noms dans cette langue. Adapter alors les
identifiants dans le tableau de bord.

## Dépannage

| Symptôme | Cause / solution |
|---|---|
| La configuration signale « Could not connect to MQTT broker » | Adresse, port ou identifiants du broker incorrects |
| L'intégration se charge, mais toutes les valeurs restent « inconnues » | Préfixe de topic ou UID ne correspondent pas à la borne ; MQTT non activé sur la borne |
| Commuter n'a aucun effet | MQTT de la borne est en « lecture seule » ; ou le réglage nécessite un redémarrage de la borne |
| « No connection to the MQTT broker » lors d'une commande | Le broker est injoignable ; la commande n'a pas été envoyée |
| « The wallbox has not sent its settings … yet » | Peu après le démarrage de Home Assistant ; patienter un instant et réessayer |
| Un mode de charge ne peut pas être choisi | La borne ne le propose pas (surplus PV ou Eco non actif) |
| Toutes les entités « indisponibles » | Le broker MQTT est injoignable |

Journal détaillé dans `configuration.yaml` :

```yaml
logger:
  logs:
    custom_components.warp3_charger: debug
```

## Limitations connues

* Les noms des entités suivent la langue de Home Assistant. Les textes
  d'état et les options de sélection sont en allemand.
* L'intégration ne détecte pas si la borne elle-même est encore connectée
  au broker. Si la borne tombe en panne, les dernières valeurs restent
  affichées.
* Deux compteurs qui changent chaque seconde (« Laufzeit » durée de
  fonctionnement, « Zeit seit Statuswechsel » temps depuis le changement
  d'état) sont désactivés par défaut.
* Certaines fonctions utilisent des topics non décrits dans la documentation
  de l'API de Tinkerforge, qui peuvent changer avec un nouveau firmware : le
  plan de charge Eco (`eco/charge_plan`), la liste des modes de charge
  proposés (`charge_manager/supported_charge_modes`) ainsi que la puissance
  au point de raccordement et le surplus PV
  (`power_manager/low_level_state`).
* Les tests s'exécutent contre un broker simulé avec les données d'une
  WARP3 Charger Smart (firmware 2.9).

## Tests

```sh
pip install pytest-homeassistant-custom-component "paho-mqtt>=2.0.0"
pytest
```

Les tests démarrent une instance de test de Home Assistant et remplacent le
client MQTT par une imitation. Ils ne remplacent pas un test sur du matériel
réel.

## Origine et licence

Implémentation propre fondée sur la documentation publique de l'API du WARP
Charger (<https://docs.warp-charger.com>), vérifiée par rapport à son état
du 8 novembre 2026.

Licence : MIT, voir [LICENSE](LICENSE). WARP et Tinkerforge sont des
marques de Tinkerforge GmbH.
