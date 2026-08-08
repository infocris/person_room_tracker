# Person Room Tracker

Custom integration Home Assistant qui infère **la pièce d'une seule personne** à partir de capteurs d'occupation / mouvement (mmWave, PIR, etc.), sans BLE.

## Principe

Si la personne est à la maison, sa position = la pièce dont au moins un capteur d'occupation est `on`.

Règles v1 :

1. Entité home/away en état away → `away`
2. Exactement une pièce active → cette pièce
3. Plusieurs pièces actives → pièce dont le dernier passage à `on` est le plus récent
4. Aucune pièce active → conserve la dernière pièce pendant le *holdover* (défaut 120 s), puis `unknown`

## Installation locale

Le dépôt source est dans `~/person_room_tracker`. Le composant doit vivre dans la config HA :

```bash
# Depuis la machine hôte (Docker Home Assistant)
docker cp ~/person_room_tracker/custom_components/person_room_tracker \
  homeassistant:/config/custom_components/person_room_tracker

# Redémarrer Home Assistant
docker restart homeassistant
```

Ou, pour resynchroniser après modification :

```bash
~/person_room_tracker/scripts/install_to_ha.sh
```

Puis dans HA : **Paramètres → Appareils et services → Ajouter une intégration → Person Room Tracker**.

## Configuration (UI)

1. Nom de la personne
2. Entité home/away optionnelle (`person.*` ou `device_tracker.*`)
3. Holdover en secondes
4. Une ou plusieurs pièces : nom + binary sensors d'occupation

## Entités créées

| Entité | Rôle |
|--------|------|
| `sensor.<slug>_room` | Pièce courante (`salon`, `away`, `unknown`, …) |
| `device_tracker.<slug>` | `home` / `not_home` + attribut `room` |

Attributs utiles : `confidence` (`single` / `multi` / `holdover` / `away` / `unknown`), `active_rooms`, `source_entity`, `since`.

## Tests unitaires

```bash
cd ~/person_room_tracker
python3 -m pytest tests/ -q
```

(Pas besoin de Home Assistant pour les tests du moteur.)

## Checklist de validation sur l'instance HA

1. [ ] Redémarrage HA sans erreur dans les logs (`person_room_tracker`)
2. [ ] Intégration visible dans « Ajouter une intégration »
3. [ ] Configurer 2–3 pièces avec de vrais `binary_sensor`
4. [ ] Activer un capteur → `sensor.*_room` passe à cette pièce (`confidence: single`)
5. [ ] Activer deux pièces → pièce du capteur le plus récemment allumé (`multi`)
6. [ ] Tout éteindre → holdover puis `unknown`
7. [ ] Person away → état `away` / tracker `not_home`
8. [ ] Options → modifier holdover ou reconstruire les pièces, puis reload OK

## Limites

- Une seule personne (hypothèse « seule à la maison »)
- Les capteurs d'occupation ne donnent pas d'identité : si plusieurs occupants, l'inférence est fausse
- Pas de Bayesian / BLE / carte floorplan en v1
