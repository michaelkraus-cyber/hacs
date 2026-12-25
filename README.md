# Vokabeltrainer für Home Assistant

Eine Integration, mit der Kinder Englisch-Vokabeln direkt in Home Assistant
lernen – am Handy oder Tablet, per Sprache oder Tastatur. Eltern geben die
Vokabeln vor, sehen den Lernstand und legen Belohnungen fest.

## Was sie kann

- **Abfrage per Sprache**: „Was heißt auf Englisch: das Haus?“ wird vorgelesen,
  die Antwort wird gesprochen und erkannt. Ohne Mikrofon wird getippt.
- **Beide Richtungen**, gemischt oder fest (Deutsch → Englisch, Englisch → Deutsch).
- **Wiederholen nach Plan**: Nach jeder richtigen Antwort wächst der Abstand
  (1, 2, 4, 7 Tage). Nach fünf richtigen Antworten in Folge gilt ein Wort als
  sicher gelernt und kommt nur noch nach 14, 30, 60 und zuletzt alle 120 Tage.
  Falsche Wörter kommen noch in derselben Runde und am nächsten Tag wieder.
- **Große Wortlisten in Portionen**: Neue Wörter werden erst mit Beispielsatz
  vorgestellt und dann abgefragt, täglich nur eine einstellbare Anzahl.
  Wiederholungen kommen immer zuerst.
- **Belohnungen**: Punkte für richtige Antworten, Tagesziel, Serie und Level.
  Punkte lassen sich gegen Belohnungen eintauschen, die die Eltern festlegen
  und bestätigen.
- **Elternbereich** (nur für Administratoren): Lektionen und Vokabeln pflegen,
  Lektionen freigeben oder pausieren, Lernstand je Kind, Einstellungen.
- **Sensoren** je Kind (Punkte, fällige Vokabeln, heute richtig, Serie, Level)
  und **Ereignisse** für eigene Automationen.

Alle Daten liegen ausschließlich in der eigenen Home-Assistant-Installation.

## Installation

1. In Home Assistant unter *Marketplace/HACS → Benutzerdefinierte Repositories*
   dieses Repository als **Integration** hinzufügen und herunterladen.
2. Home Assistant neu starten.
3. *Einstellungen → Geräte & Dienste → Integration hinzufügen → Vokabeltrainer*.
   Dort die lernenden Personen, die Spracherkennung (STT), die Sprachausgabe
   (TTS) und optional ein Gerät für Benachrichtigungen auswählen.

Danach erscheint in der Seitenleiste der Eintrag **Vokabeln**.

### Voraussetzungen für die Sprache

- Eine STT- und eine TTS-Entität, zum Beispiel aus Home Assistant Cloud.
- Das Mikrofon gibt der Browser nur über eine **https-Adresse** frei, also
  etwa über die Adresse von Home Assistant Cloud – nicht über
  `http://homeassistant.local:8123`.

## Vokabeln eintragen

Im Elternbereich einzeln oder mehrere auf einmal, je Zeile `deutsch = englisch`,
auf Wunsch mit `= Beispielsatz` dahinter.

So werden Einträge gelesen:

- Mehrere richtige Antworten trennt ein Semikolon, Schrägstrich oder Komma
  (`colour; color`, `wo, wohin`, `child, children`). Jede einzelne genügt.
- Ein ganzer Satz mit Satzzeichen am Ende wird nicht am Komma geteilt
  (`No, thank you.`).
- Zusätze in Klammern werden nicht verlangt (`(to) go`, `sie (Mehrzahl)`).
- Eine Lücke `…` darf ausgelassen oder gefüllt werden (`My name is …`).
- Stehen zwei Einträge mit derselben Frage in freigegebenen Lektionen
  (`müssen` = `must` und `müssen` = `have to`), gelten beide Antworten.

Per Aktion, zum Beispiel aus einem Skript oder von einem KI-Assistenten, der
ein Foto aus dem Vokabelheft ausgelesen hat:

```yaml
action: vokabeltrainer.add_words
data:
  lesson: "Unit 3 – At school"
  words:
    - de: das Haus
      en: house
      example: This is my house.
    - de: gehen
      en: (to) go
```

Weitere Aktionen: `vokabeltrainer.set_lesson_active` und
`vokabeltrainer.get_lessons`.

## Punkte

| Wofür | Punkte |
|---|---|
| Fällige Vokabel auf Anhieb richtig | 10 |
| Richtig im zweiten Anlauf der Runde | 3 |
| Zusätzliches Üben nicht fälliger Vokabeln | 2 |
| Vokabel sicher gelernt (fünfmal in Folge richtig, einmal je Wort) | +20 |
| Tagesziel erreicht | 30 + 5 je Serientag (höchstens 7) |
| Runde ab 5 Vokabeln beendet / fehlerfrei | 5 / 20 |

## Ereignisse

- `vokabeltrainer_session_finished`
- `vokabeltrainer_daily_goal_reached`
- `vokabeltrainer_reward_redeemed`

## Entwicklung

```bash
pip install pytest-homeassistant-custom-component
pytest
```
