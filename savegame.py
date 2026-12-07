"""Sauvegardes de la campagne (Python pur, sans Kivy) : 3 emplacements, un fichier JSON chacun.

Une sauvegarde : difficulté (0 Facile, 1 Normal, 2 Difficile), liste des missions accomplies, dates.
La campagne est linéaire : la prochaine mission est toujours la première de l'ordre qui n'est pas accomplie.
"""
import json
import os
import time

import campaign as K

SLOTS = 3
DIFF_NAMES = ('Facile', 'Normal', 'Difficile')


class SaveStore:
    def __init__(self, folder):
        self.folder = folder
        try:
            os.makedirs(folder, exist_ok=True)
        except Exception:
            pass

    def path(self, slot):
        return os.path.join(self.folder, 'campagne_%d.json' % (slot + 1))

    # -- lecture
    def load(self, slot):
        """Retourne la sauvegarde (dict) ou None si l'emplacement est vide ou illisible."""
        try:
            with open(self.path(slot), encoding='utf-8') as f:
                d = json.load(f)
            diff = int(d.get('diff', 0))
            done = [m for m in K.ORDER if m in set(d.get('done', []))]
            # linéaire : on ne garde que le début continu de la liste
            pref = []
            for mid in K.ORDER:
                if mid in done:
                    pref.append(mid)
                else:
                    break
            return dict(diff=min(max(diff, 0), 2), done=pref, created=d.get('created', 0), updated=d.get('updated', 0))
        except Exception:
            return None

    def list(self):
        return [self.load(i) for i in range(SLOTS)]

    # -- écriture
    def _write(self, slot, d):
        tmp = self.path(slot) + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f)
        os.replace(tmp, self.path(slot))      # écriture atomique : pas de fichier à moitié écrit

    def new(self, slot, diff):
        now = int(time.time())
        d = dict(diff=int(diff), done=[], created=now, updated=now)
        self._write(slot, d)
        return self.load(slot)

    def mark_done(self, slot, mid):
        """Enregistre une mission accomplie. Seule la prochaine mission de l'ordre est acceptée (campagne linéaire)."""
        d = self.load(slot)
        if d is None:
            return None
        if next_mission(d) == mid:
            d['done'].append(mid)
        d['updated'] = int(time.time())
        self._write(slot, d)
        return self.load(slot)

    def delete(self, slot):
        try:
            os.remove(self.path(slot))
        except FileNotFoundError:
            pass


def next_mission(save):
    """Identifiant de la prochaine mission, ou None si la campagne est terminée."""
    for mid in K.ORDER:
        if mid not in save['done']:
            return mid
    return None


def summary(save):
    """Texte court décrivant une sauvegarde pour l'écran de choix."""
    nxt = next_mission(save)
    if nxt is None:
        return 'Campagne terminée', '%d / %d missions' % (len(K.ORDER), len(K.ORDER))
    md = K.MISSION_BY_ID[nxt]
    if not save['done']:
        return 'Début de la campagne', 'Prochaine : %s - %s' % (nxt, md['title'])
    return 'Prochaine : %s - %s' % (nxt, md['title']), '%d / %d missions' % (len(save['done']), len(K.ORDER))
