"""Le Chemin des Rois - interface Kivy (jalon 0.1).

Tout est dessine directement avec des instructions graphiques (canvas), a partir de la taille de l'ecran.
Les touchers sont captes au niveau de la fenetre (Window.bind) pour que les boutons reagissent toujours.
Le moteur (corridor.py) ne depend pas de Kivy.
"""
import base64
import io
import json
import math
import os
import random
import time
import traceback

from kivy.app import App
from kivy.base import ExceptionHandler, ExceptionManager
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.text import Label as CoreLabel
from kivy.core.window import Window
from kivy.graphics import (Color, Ellipse, Line, PopMatrix, PushMatrix, Rectangle, Rotate, RoundedRectangle, Scale, Translate,
                           Triangle)
from kivy.graphics.texture import Texture
from kivy.metrics import dp
from kivy.uix.widget import Widget

import campaign as K
import corridor as C
import savegame as S
import netplay as N
from assets_data import DATA
from factions_data import FACTION_DATA
from items_data import ITEMS_DATA
from sounds_data import SND

DATA.update(ITEMS_DATA)
DATA.update(FACTION_DATA)

try:
    from kivy.core.audio import SoundLoader
except Exception:
    SoundLoader = None

APP = None
_ERR = set()
ERRS = []          # dernieres erreurs (affichees dans le journal du jeu)
VIEW_W = 900.0     # largeur du couloir visible a l'ecran (unites du moteur)
LANE_DY = 16.0     # decalage vertical entre files (dp)


# ------------------------------------------------------------------ journal d'erreurs
def log_error(tag='?'):
    try:
        msg = traceback.format_exc()
        key = (tag, msg[-160:])
        if key in _ERR or len(_ERR) > 60:
            return
        _ERR.add(key)
        line = '[%s] %s | %s' % (time.strftime('%d/%m %H:%M:%S'), tag, msg.strip().splitlines()[-1][:140])
        ERRS.append(line)
        del ERRS[:-12]
        base = APP.user_data_dir if APP else '.'
        with open(os.path.join(base, 'crash.log'), 'a') as f:
            f.write('[%s] %s\n%s\n' % (time.strftime('%d/%m %H:%M:%S'), tag, msg))
        if APP:
            APP.last_error = line
    except Exception:
        pass


class _Handler(ExceptionHandler):
    def handle_exception(self, inst):
        log_error('kivy')
        return ExceptionManager.PASS


# ------------------------------------------------------------------ textures et textes
_T = {}
_missing = set()


def blank_tex():
    t = Texture.create(size=(2, 2), colorfmt='rgba')
    t.blit_buffer(b'\x00' * 16, colorfmt='rgba', bufferfmt='ubyte')
    return t


def tex(name):
    t = _T.get(name)
    if t is None:
        try:
            t = CoreImage(io.BytesIO(base64.b64decode(DATA[name])), ext='png').texture
            t.mag_filter = 'linear'
            t.min_filter = 'linear'
        except Exception:
            if name not in _missing:
                _missing.add(name)
                log_error('texture ' + name)
            t = blank_tex()
        _T[name] = t
    return t


def hflip_coords(t):
    """Coordonnees de texture en miroir horizontal, valables quelle que soit l'orientation native de la texture."""
    c = t.tex_coords
    return (c[2], c[3], c[0], c[1], c[6], c[7], c[4], c[5])


_TXT = {}
_MIRROR = [False]            # vrai pendant le dessin du terrain inversé (invité en réseau) : les textes sont alors retournés une 2e fois


def ctext(s, fs, col=(1, 1, 1, 1), bold=True, wrap=None, halign='center'):
    """Texture de texte avec contour (mise en cache)."""
    key = (s, round(fs, 1), col, bold, int(wrap) if wrap else 0, halign)
    t = _TXT.get(key)
    if t is None:
        kw = dict(text=s, font_size=fs, bold=bold, color=col, outline_width=max(1, int(dp(1))),
                  outline_color=(0, 0, 0, 1))
        if wrap:
            kw['text_size'] = (wrap, None)
            kw['halign'] = halign
        cl = CoreLabel(**kw)
        cl.refresh()
        t = cl.texture
        if len(_TXT) > 500:
            _TXT.clear()
        _TXT[key] = t
    return t


def text(s, x, y, fs, col=(1, 1, 1, 1), anchor='c', bold=True, wrap=None, halign='center', alpha=1.0):
    """Dessine un texte centre sur (x, y) ; anchor : 'c' centre, 'l' bord gauche en x, 'r' bord droit en x."""
    t = ctext(s, fs, col, bold, wrap, halign)
    w, h = t.size
    px = x - w / 2 if anchor == 'c' else (x if anchor == 'l' else x - w)
    Color(1, 1, 1, alpha)
    if _MIRROR[0]:
        Rectangle(texture=t, pos=(px, y - h / 2), size=(w, h), tex_coords=hflip_coords(t))
    else:
        Rectangle(texture=t, pos=(px, y - h / 2), size=(w, h))
    return w, h


def pic(name, x, y, w, h, flip=False, col=(1, 1, 1, 1)):
    t = tex(name)
    Color(*col)
    if flip:
        Rectangle(texture=t, pos=(x, y), size=(w, h), tex_coords=hflip_coords(t))
    else:
        Rectangle(texture=t, pos=(x, y), size=(w, h))


def rrect(x, y, w, h, col, r=None):
    Color(*col)
    RoundedRectangle(pos=(x, y), size=(w, h), radius=[r if r is not None else dp(8)])


def bar(x, y, w, h, frac, col, bg=(0, 0, 0, 0.6)):
    Color(*bg)
    Rectangle(pos=(x, y), size=(w, h))
    frac = max(0.0, min(1.0, frac))
    if frac > 0:
        Color(*col)
        Rectangle(pos=(x, y), size=(w * frac, h))


# ------------------------------------------------------------------ sons
class Snd:
    def __init__(self, folder):
        self.dir = folder
        self.sound, self.music_on = True, True
        self.cache, self.last = {}, {}
        self.cur, self.cur_name = None, None
        try:
            os.makedirs(folder, exist_ok=True)
            for k, v in SND.items():
                p = os.path.join(folder, k + '.ogg')
                data = base64.b64decode(v)
                if not os.path.exists(p) or os.path.getsize(p) != len(data):
                    with open(p, 'wb') as f:
                        f.write(data)
        except Exception:
            log_error('sons')

    def get(self, name):
        if SoundLoader is None:
            return None
        s = self.cache.get(name)
        if s is None:
            try:
                s = SoundLoader.load(os.path.join(self.dir, name + '.ogg'))
            except Exception:
                s = None
            self.cache[name] = s
        return s

    def play(self, name, vol=0.7):
        if not self.sound:
            return
        now = time.time()
        if now - self.last.get(name, 0) < 0.09:
            return
        self.last[name] = now
        try:
            s = self.get(name)
            if s:
                s.volume = vol
                s.play()
        except Exception:
            log_error('play ' + name)

    def music(self, name, vol=0.45):
        try:
            if self.cur_name == name and self.cur and self.cur.state == 'play':
                return
            self.stop_music()
            self.cur_name = name
            if not self.music_on:
                return
            s = self.get(name)
            if s:
                s.loop = True
                s.volume = vol
                s.play()
                self.cur = s
        except Exception:
            log_error('musique ' + name)

    def stop_music(self):
        try:
            if self.cur:
                self.cur.stop()
        except Exception:
            pass
        self.cur, self.cur_name = None, None

    def toggle(self):
        on = not (self.sound or self.music_on)
        self.sound = self.music_on = on
        if on:
            self.cur_name = None
        else:
            self.stop_music()


# ------------------------------------------------------------------ vue principale
STANCE_ICON = {'hold': 'i_stop', 'advance': 'i_amove', 'retreat': 'i_home', 'follow': 'i_pop'}
PROJ = {'kingdom': 'arrow', 'horde': 'proj_bolt', 'nightelf': 'proj_orb', 'undead': 'proj_bolt'}
RING_COL = {'hit': (1.0, 0.55, 0.25), 'buff': (1.0, 0.9, 0.3), 'heal': (0.4, 1.0, 0.5)}
DLG_WORDS_PER_S = 13.0        # vitesse d'affichage des dialogues (mots par seconde)
DIFF_NAMES = ('Facile', 'Normal', 'Difficile')
SPARK = {'kingdom': (0.72, 0.88, 1.0), 'horde': (1.0, 0.62, 0.28), 'nightelf': (0.82, 0.62, 1.0),
         'undead': (0.55, 1.0, 0.62), 'neutral': (1.0, 0.85, 0.4), 'spell': (1.0, 1.0, 0.65)}
CREST = {'kingdom': 'ab_k', 'horde': 'ab_h', 'nightelf': 'ab_n', 'undead': 'ab_u'}


class GameView(Widget):
    def __init__(self, app, **kw):
        super().__init__(**kw)
        self.app = app
        self.state = 'menu'
        self.diff = 1
        self.g = None
        self.hit = []
        self.roles = {}
        self.stick = None
        self.move = 0.0
        self.my = 0.0
        self.atk = False
        self.hold = None
        self.fxs = []
        self.cam = 0.0
        self.t = 0.0
        self.end_t = 0.0
        self.game_t = 0.0
        self.dbg = 'aucun toucher reçu'
        self.tpos = {}
        self.kb = {}
        self.shake = 0.0
        self.fx_full = True
        self.mission = None
        self.dlg = []
        self.dlg_i = 0
        self.after_dlg = 'game'
        self.brief_id = '1.1'
        self.store = S.SaveStore(os.path.join(self.app.user_data_dir, 'saves'))
        self.slot = None          # emplacement de la campagne en cours (0 a 2)
        self.camp = None          # sa sauvegarde (difficulté, missions accomplies)
        self.confirm = None       # demande de confirmation en cours
        Window.bind(on_touch_down=self.t_down, on_touch_move=self.t_move, on_touch_up=self.t_up,
                    on_keyboard=self.on_key)
        Clock.schedule_interval(self.frame, 1 / 30.)
        self.app.snd.music('music_menu', 0.4)

    # -------------------------------------------------------------- campagne : sauvegardes
    def enter_campaign(self, slot):
        self.slot = slot
        self.camp = self.store.load(slot)
        self.card_t0 = self.t
        self.state = ('recap' if self.camp['done'] else 'campaign') if self.camp else 'menu'

    def new_campaign(self, slot):
        self.camp = self.store.new(slot, self.new_diff)
        self.slot = slot
        self.state = 'campaign'

    # -------------------------------------------------------------- partie
    def start_mission(self, mid):
        self.mission = K.Mission(mid, self.camp['diff'] if self.camp else 0)
        self.g = self.mission.create_game()
        self.roles, self.stick, self.move, self.atk, self.hold = {}, None, 0.0, False, None
        self.fxs = []
        self.kb = {}
        self.shake = 0.0
        self.end_t = 0.0
        self.game_t = 0.0
        self.me = 0
        self.cam = self.g.heroes[0].x - VIEW_W * 0.3
        self.state = 'game'
        self.app.snd.music('music_battle', 0.4)

    def open_dialog(self, lines):
        self.dlg = list(lines)
        self.dlg_i = 0
        self.dlg_t0 = self.t
        self.after_dlg = 'mend' if (self.mission and self.mission.finished) else 'game'
        self.roles, self.stick, self.move, self.atk = {}, None, 0.0, False
        self.state = 'dialog'

    def finish_mission(self):
        m = self.mission
        if m and m.won:
            try:
                self.camp = self.store.mark_done(self.slot, m.mid) or self.camp
            except Exception:
                log_error('sauvegarde')
        self.card_t0 = self.t
        self.state = 'actend' if (m and m.won and K.last_of_act(m.mid)) else 'mend'
        self.app.snd.play('sfx_win' if (m and m.won) else 'sfx_lose', 0.9)

    def start(self):
        self.mission = None
        enemy = random.choice([f for f in C.FACTION_ORDER if f != self.sel_fac])
        self.g = C.Game(self.sel_fac, enemy, diff=self.diff, hero0=self.sel_hero)
        self.g.set_stance(0, 'follow')
        self.begin_game(0)

    def begin_game(self, me):
        """Remet à zéro l'interface de jeu ; me = camp du joueur sur ce téléphone."""
        self.me = me
        self.roles, self.stick, self.move, self.atk, self.hold = {}, None, 0.0, False, None
        self.fxs = []
        self.kb = {}
        self.shake = 0.0
        self.end_t = 0.0
        self.game_t = 0.0
        self.cam = self.g.heroes[me].x - VIEW_W * 0.3
        self.state = 'game'
        self.app.snd.music('music_battle', 0.4)

    # -------------------------------------------------------------- partie à deux téléphones
    def act(self, cmd, *args):
        """Action du joueur sur son camp : exécutée ici (solo ou hôte), ou envoyée à l'hôte (invité)."""
        g = self.g
        if self.net and self.net.role == 'guest':
            self.net.send_cmd(cmd, args)
            return True
        fn = dict(q=g.queue_unit, b=g.buy, u=g.use_item, s=g.set_stance, l=g.learn, c=g.cast)[cmd]
        return fn(self.me, *args)

    def mp_close(self):
        for o in (self.net, getattr(self, 'mp_listener', None), getattr(self, 'mp_beacon', None),
                  getattr(self, 'mp_finder', None), getattr(self, 'mp_conn', None)):
            try:
                if o:
                    o.close()
            except Exception:
                pass
        self.net = self.mp_listener = self.mp_beacon = self.mp_finder = self.mp_conn = None
        self.mp_role = None

    def mp_picked(self):
        """Le joueur a choisi son peuple et son héros : l'hôte ouvre la partie, l'invité cherche une partie."""
        self.mp_msg = ''
        try:
            if self.mp_role == 'host':
                self.mp_listener = N.Listener(N.PORT)
                self.mp_beacon = N.Beacon('Chemin des Rois', N.PORT)
                self.mp_ips = N.local_ips()
                self.state = 'mphost'
            else:
                self.mp_finder = N.Finder(N.PORT)
                self.state = 'mpjoin'
        except OSError as e:
            self.mp_close()
            self.mp_msg = 'Réseau indisponible : %s' % (e.strerror or e)
            self.state = 'mp'

    def mp_connect(self, ip):
        self.mp_ip = ip
        if self.mp_conn:
            self.mp_conn.close()
        self.mp_conn = N.Connector(ip, N.PORT)
        self.mp_msg = ''
        self.state = 'mpconn'

    def mp_tick(self, dt):
        """Préparation de la partie (attente, connexion, accueil) et surveillance de la liaison en jeu."""
        try:
            st = self.state
            if st == 'mphost':
                self.mp_beacon.tick(dt)
                link = self.mp_listener.accept()
                if link:
                    self.net = N.Session('host', link)
                if self.net:
                    self.net.pump(dt)
                    if self.net.peer is not None:
                        self.mp_host_start()
                    elif self.net.lost:
                        self.net = None
            elif st == 'mpjoin' and self.mp_finder:
                self.mp_finder.tick()
            elif st == 'mpconn':
                if self.net is None:
                    link = self.mp_conn.poll()
                    if link:
                        self.net = N.Session('guest', link)
                        self.net.hello((self.sel_fac, self.sel_hero), 'Invité')
                    elif self.mp_conn.err:
                        self.mp_msg = 'Connexion impossible : %s' % self.mp_conn.err
                        self.mp_conn.close()
                        self.mp_conn = None
                        self.state = 'mpjoin'
                else:
                    self.net.pump(dt)
                    if self.net.reply is not None and not self.net.reply.get('ok'):
                        self.mp_msg = self.net.reply.get('msg') or 'Partie refusée'
                        self.net.close(False)
                        self.net = None
                        self.state = 'mpjoin'
                    elif self.net.snap is not None:
                        self.guest_start()
                    elif self.net.lost:
                        self.mp_msg = self.net.lost
                        self.net = None
                        self.state = 'mpjoin'
            elif self.net and self.state in ('game', 'shop', 'pause', 'confirm', 'end'):
                if self.net.role == 'host':
                    self.net.pump(dt)
                if self.net.lost and self.state != 'end':
                    self.notice = self.net.lost
                    self.net.close(False)
                    self.net = None
                    self.g = None
                    self.state = 'mpend'
        except Exception:
            log_error('mp_tick')

    def mp_host_start(self):
        peer = self.net.peer
        try:
            fac, hero = peer['pick']
            if peer.get('v') != N.PROTO or peer.get('ver') != C.VERSION:
                raise ValueError("versions différentes du jeu (%s / %s)" % (C.VERSION, peer.get('ver')))
            self.g = C.Game(self.sel_fac, fac, diff=1, hero0=self.sel_hero, hero1=int(hero), pvp=True)
        except Exception as e:
            self.net.accept_peer(False, 'Partie refusée : %s' % e)
            self.net.peer = None
            return
        self.mission = None
        self.g.set_stance(0, 'follow')
        self.g.set_stance(1, 'follow')
        self.net.accept_peer(True)
        for o in (self.mp_listener, self.mp_beacon):
            o.close()
        self.mp_listener = self.mp_beacon = None
        self.mp_role = None
        self.net.send_state(self.g, 1.0)
        self.begin_game(0)

    def host_inputs(self):
        """Hôte : applique les commandes et le déplacement reçus de l'invité à son camp (le 1)."""
        net = self.net
        for cmd, args in net.cmds:
            N.apply_command(self.g, 1, cmd, args)
        net.cmds = []
        mv, at, my = net.inp
        self.g.set_input(1, mv, at, my)

    def guest_start(self):
        self.guest_receive()
        if self.g is None:
            return
        self.mission = None
        self.mp_conn = None
        self.mp_role = None
        self.begin_game(1)

    def guest_receive(self):
        net = self.net
        if net.snap is None:
            return
        blob, net.snap = net.snap, None
        try:
            g, fx = N.decode_state(blob)
        except Exception:
            log_error('etat reseau')
            return
        self.g = g
        net.winner = g.winner
        for f in fx:
            self.on_fx(f)

    def guest_step(self, dt):
        """Invité : applique le dernier état de l'hôte, puis prolonge la simulation entre deux états."""
        net = self.net
        net.pump(dt)
        self.guest_receive()
        g = self.g
        g.set_input(self.me, self.move, self.atk, self.my)
        g.update(dt)
        g.pop_fx()                       # les effets de cette prolongation sont ignorés : ceux de l'hôte font foi
        g.winner = net.winner
        net.send_input(self.move, self.atk, self.my, dt)

    def to_menu(self):
        self.mp_close()
        self.state = 'campaign' if self.mission else 'menu'
        self.g = None
        self.roles, self.stick, self.move, self.atk, self.hold = {}, None, 0.0, False, None
        self.app.snd.music('music_menu', 0.4)

    # -------------------------------------------------------------- boucle
    def frame(self, dt):
        try:
            dt = min(dt, 0.1)
            self.t += dt
            if self.net or self.mp_role:
                self.mp_tick(dt)
            if self.g and (self.state == 'game' or (self.net and self.state in ('shop', 'pause', 'confirm'))):
                self.update_game(dt)
            self.draw()
        except Exception:
            log_error('frame')

    def update_game(self, dt):
        g = self.g
        self.game_t += dt
        W = Window.width
        # appui long sur une carte : cinq unites d'un coup
        if self.hold:
            uid, kind, t0, done = self.hold
            if not done and self.t - t0 > 0.45:
                self.act('q', kind, 4)
                self.hold = (uid, kind, t0, True)
        if self.stick is None:
            self.my = 0.0
        if self.net and self.net.role == 'guest':
            self.guest_step(dt)
            g = self.g
        else:
            if self.net:
                self.host_inputs()
            g.set_input(self.me, self.move, self.atk, self.my)
            g.update(dt)
            fx = g.pop_fx()
            for f in fx:
                self.on_fx(f)
            if self.net:
                self.net.pending_fx += fx
                self.net.send_state(g, dt)
        h = g.heroes[self.me]
        target = h.x - VIEW_W / 2 + h.face * VIEW_W * 0.08
        target = max(-60.0, min(C.LENGTH - VIEW_W + 60.0, target))
        self.cam += (target - self.cam) * min(1.0, dt * 5.0)
        for f in self.fxs:
            f['age'] += dt
        self.fxs = [f for f in self.fxs if f['age'] < f['dur']][-220:]
        for u in list(self.kb):
            self.kb[u][2] += dt
            if self.kb[u][2] > 0.2:
                del self.kb[u]
        self.shake = max(0.0, self.shake - dt)
        if self.mission:
            lines = self.mission.update(g, dt)
            if lines:
                self.open_dialog(lines)
                if self.mission.finished and not self.mission.won:
                    self.after_dlg = 'mend'
            elif self.mission.finished:
                self.end_t += dt
                if self.end_t > 1.2:
                    self.finish_mission()
            return
        if g.winner is not None:
            self.end_t += dt
            if self.end_t > 1.6:
                self.state = 'end'
                self.roles, self.stick, self.move, self.atk = {}, None, 0.0, False
                self.app.snd.play('sfx_win' if g.winner == self.me else 'sfx_lose', 0.9)

    def on_fx(self, f):
        k = f[0]
        g = self.g
        if k == 'snd':
            self.app.snd.play(f[1], 0.5)
        elif k == 'proj':
            _, x0, x1, team, kind = f
            name = 'proj_rock' if kind == 'heavy' and g.facs[team] == 'kingdom' else PROJ.get(g.facs[team], 'arrow')
            self.fxs.append(dict(k='proj', x0=x0, x1=x1, team=team, tex=name, age=0.0,
                                 dur=max(0.12, abs(x1 - x0) / 650.0)))
        elif k == 'hit':
            _, tx, ty, uid, ateam, akind, dealt, ax = f
            spell = akind == 'spell'
            dist = abs(tx - ax)
            melee = dist <= 60 or spell
            big = akind in ('heavy', 'hero', 'spell', 'brute') or dealt >= 40
            fac = 'neutral' if ateam == 2 else g.facs[ateam]
            if spell:
                fac = 'spell'
            delay = 0.0 if melee else max(0.12, dist / 650.0)
            self.fxs.append(dict(k='hit', x=tx, y=ty, fac=fac, big=big, seed=(abs(uid) * 0.7) % 6.28, age=0.0,
                                 delay=delay, dur=delay + 0.24))
            if uid > 0 and (melee or big):
                self.kb[uid] = [(1 if tx >= ax else -1), dp(10) if big else dp(5.5), 0.0]
            hero_ids = (g.heroes[0].uid, g.heroes[1].uid)
            if (self.fx_full and uid > 0 and dealt >= 8 and akind not in ('hero', 'spell') and uid not in hero_ids
                    and sum(1 for q in self.fxs if q['k'] == 'num') < 12):
                self.fxs.append(dict(k='num', x=tx, y=ty, amt=dealt, team=ateam, age=0.0, delay=delay, dur=delay + 0.7))
        elif k == 'dmg':
            self.fxs.append(dict(k='dmg', x=f[1], y=f[2], amt=f[3], team=f[4], hero=f[5], age=0.0, dur=0.85))
        elif k == 'death':
            _, x, team, kind, y, face = f
            if kind == 'hero':
                hh = g.heroes[team]
                name, r = 'ic_%s_%s_%d' % (hh.fac, hh.icon_kind, team), hh.r * hh.scale
            elif team == 2:
                name, r = C.MOBS[kind]['icon'], C.MOBS[kind]['r']
            else:
                name, r = 'ic_%s_%s_%d' % (g.facs[team], kind, team), g.stats[team][kind]['r']
            self.fxs.append(dict(k='death', x=x, y=y, team=team, name=name, r=r, face=face, age=0.0, dur=0.85))
        elif k == 'ring':
            self.fxs.append(dict(k='ring', x=f[1], r=f[2], team=f[3], style=f[4], age=0.0, dur=0.55))
            if f[4] == 'hit' and f[2] >= 200:
                self.shake = 0.3
        elif k == 'cast':
            self.fxs.append(dict(k='label', x=f[1], text=f[2], team=f[3], age=0.0, dur=1.3))
        elif k == 'zap':
            self.fxs.append(dict(k='zap', x0=f[1], y0=f[2], x1=f[3], y1=f[4], age=0.0, dur=0.3))

    # -------------------------------------------------------------- mise en page
    def reg(self, name, kind, a, b, c, d=0):
        self.hit.append((name, kind, a, b, c, d))

    def hit_at(self, x, y):
        for name, kind, a, b, c, d in reversed(self.hit):
            if kind == 'r':
                if a <= x <= a + c and b <= y <= b + d:
                    return name
            elif (x - a) ** 2 + (y - b) ** 2 <= c * c:
                return name
        return None

    # -------------------------------------------------------------- dessin
    def draw(self):
        self.canvas.clear()
        self.hit = []
        W, H = Window.width, Window.height
        with self.canvas:
            if self.state == 'menu':
                self.safe(self.draw_menu, W, H)
            elif self.state == 'select':
                self.safe(self.draw_select, W, H)
            elif self.state == 'actcard':
                self.safe(self.draw_actcard, W, H)
            elif self.state == 'actend':
                self.safe(self.draw_actend, W, H)
            elif self.state == 'recap':
                self.safe(self.draw_recap, W, H)
            elif self.state == 'pvp':
                self.safe(self.draw_pvp, W, H)
            elif self.state == 'mp':
                self.safe(self.draw_mp, W, H)
            elif self.state == 'mphost':
                self.safe(self.draw_mphost, W, H)
            elif self.state == 'mpjoin':
                self.safe(self.draw_mpjoin, W, H)
            elif self.state == 'mpconn':
                self.safe(self.draw_mpconn, W, H)
            elif self.state == 'mpend':
                self.safe(self.draw_mpend, W, H)
            elif self.state == 'newcamp':
                self.safe(self.draw_newcamp, W, H)
            elif self.state == 'loadcamp':
                self.safe(self.draw_loadcamp, W, H)
            elif self.state == 'confirm':
                self.safe(self.draw_confirm, W, H)
            elif self.state == 'campaign':
                self.safe(self.draw_campaign, W, H)
            elif self.state == 'brief':
                self.safe(self.draw_brief, W, H)
            elif self.state == 'log':
                self.safe(self.draw_log, W, H)
            elif self.state == 'help':
                self.safe(self.draw_help, W, H)
            elif self.g:
                self.safe(self.draw_world, W, H)
                self.safe(self.draw_hud, W, H, self.state == 'game')
                if self.state == 'shop':
                    self.safe(self.draw_shop, W, H)
                elif self.state == 'dialog':
                    self.safe(self.draw_dialog, W, H)
                elif self.state == 'mend':
                    self.safe(self.draw_mend, W, H)
                elif self.state == 'pause':
                    self.safe(self.draw_pause, W, H)
                elif self.state == 'end':
                    self.safe(self.draw_end, W, H)
            err = getattr(self.app, 'last_error', '')
            if err:
                text(err[:110], W / 2, dp(8), dp(9), (1, 0.45, 0.4, 1), bold=False)

    def safe(self, fn, *a):
        try:
            fn(*a)
        except Exception:
            log_error(fn.__name__)

    # ---- fond (ciel, montagnes, collines, herbe, route)
    def backdrop(self, W, H, cam, gy, hy):
        S = W / VIEW_W
        Color(0.36, 0.62, 0.92, 1)
        Rectangle(pos=(0, hy), size=(W, H - hy))
        Color(0.55, 0.78, 0.96, 1)
        Rectangle(pos=(0, hy), size=(W, (H - hy) * 0.5))
        Color(0.72, 0.88, 0.98, 1)
        Rectangle(pos=(0, hy), size=(W, (H - hy) * 0.18))
        for name, fac, hh, dy in (('mtn_far', 0.10, H * 0.30, -0.10), ('hills', 0.25, H * 0.20, -0.30)):
            t = tex(name)
            tw = t.width * (hh / t.height)
            off = -((cam * S * fac) % tw)
            n = int(W / tw) + 2
            for i in range(n):
                pic(name, off + i * tw, hy + hh * dy, tw + 1, hh)
        ts = dp(128)
        off = -((cam * S) % ts)
        rows = int(hy / ts) + 1
        for r in range(rows):
            for c in range(int(W / ts) + 2):
                pic('grass', off + c * ts, r * ts, ts + 1, ts + 1)
        rh = dp(130)
        rs = rh
        off = -((cam * S) % rs)
        for c in range(int(W / rs) + 2):
            pic('dirt', off + c * rs, gy - dp(68), rs + 1, rh, col=(1, 1, 1, 0.9))

    @property
    def mirror(self):
        """Vrai pour l'invité d'une partie en réseau : son camp est à droite, on lui montre le terrain en miroir."""
        return bool(self.net and self.net.role == 'guest')

    def draw_world(self, W, H):
        if not self.mirror:
            self.draw_world_raw(W, H)
            return
        PushMatrix()
        Translate(W, 0, 0)
        Scale(-1, 1, 1)
        _MIRROR[0] = True
        try:
            self.draw_world_raw(W, H)
        finally:
            _MIRROR[0] = False
            PopMatrix()

    def draw_world_raw(self, W, H):
        g = self.g
        S = W / VIEW_W
        cam = self.cam
        if self.shake > 0:
            cam += random.uniform(-1, 1) * dp(5) * (self.shake / 0.3) / S
        hy = H * 0.50
        gy = H * 0.285
        self.backdrop(W, H, cam, gy, hy)
        # bases
        for t in (0, 1):
            b = g.bases[t]
            name = 'b_%s_hq_%d' % (g.facs[t], t)
            tt = tex(name)
            bw = C.BASE_R * 2.7 * S
            bh = bw * tt.height / float(tt.width)
            bx = (b.x - cam) * S
            if -bw < bx < W + bw:
                col = (1, 0.65, 0.65, 1) if b.flash > 0 else (1, 1, 1, 1)
                Color(0, 0, 0, 0.25)
                Ellipse(pos=(bx - bw * 0.45, gy - dp(14)), size=(bw * 0.9, dp(14)))
                pic(name, bx - bw / 2, gy - dp(10), bw, bh, col=col)
                bar(bx - bw * 0.4, gy - dp(10) + bh + dp(4), bw * 0.8, dp(7), b.hp / b.maxhp,
                    (0.3, 0.9, 0.4, 1) if t == self.me else (0.95, 0.35, 0.3, 1))
        # unites (fond d'abord)
        ents = list(g.units) + list(g.mobs) + [h for h in g.heroes if not h.dead]
        ents.sort(key=lambda e: -e.y)
        for e in ents:
            self.draw_unit(e, S, cam, gy)
        h0 = g.heroes[self.me]
        tg = h0.tgt
        if tg is not None and not h0.dead and tg.hp > 0:
            tx = (tg.x - cam) * S
            tfoot = gy + tg.y * dp(LANE_DY)
            tsz = tg.r * 3.4 * S * (tg.scale if tg.hero else 1.0)
            if h0.tgt_in:
                Color(1, 0.25, 0.2, 0.9)
                Line(ellipse=(tx - tsz * 0.34, tfoot - dp(5), tsz * 0.68, dp(11)), width=dp(2))
                Color(1, 0.25, 0.2, 0.95)
            else:
                Color(1, 0.9, 0.4, 0.45)
            my = tfoot + tsz * 0.86 + dp(22) + dp(3) * math.sin(self.t * 8)
            Triangle(points=[tx, my, tx - dp(6), my + dp(10), tx + dp(6), my + dp(10)])
        for f in self.fxs:
            self.draw_fx(f, S, cam, gy)

    def draw_unit(self, e, S, cam, gy):
        g = self.g
        cx = (e.x - cam) * S
        W = Window.width
        if cx < -dp(120) or cx > W + dp(120):
            return
        scale = e.scale if e.hero else 1.0
        sz = e.r * 3.4 * S * scale
        kind = e.icon_kind if e.hero else e.kind
        name = e.icon if e.team == 2 else 'ic_%s_%s_%d' % (g.facs[e.team], kind, e.team)
        foot = gy + e.y * dp(LANE_DY)
        bob = abs(math.sin(self.t * 9 + e.uid)) * dp(3) if e.moving else 0.0
        q = e.atk_t / 0.18 if e.atk_t > 0 else 0.0
        melee = e.st['rng'] <= 60
        if q > 0:
            lunge = e.face * dp(9) * math.sin(math.pi * (1 - q)) if melee else -e.face * dp(3.5) * q
        else:
            lunge = 0.0
        kb = self.kb.get(e.uid)
        if kb:
            lunge += kb[0] * kb[1] * (1 - kb[2] / 0.2) ** 2
        Color(0, 0, 0, 0.28)
        Ellipse(pos=(cx - sz * 0.30, foot - dp(3)), size=(sz * 0.6, dp(7)))
        if e.buff or getattr(e, 'invuln', 0) > 0:
            Color(1.0, 0.9, 0.3, 0.7)
            Line(ellipse=(cx - sz * 0.32, foot - dp(4), sz * 0.64, dp(9)), width=dp(1.5))
        col = (1, 0.6, 0.6, 1) if e.flash > 0 else ((0.85, 1, 0.7, 1) if e.team == 2 else (1, 1, 1, 1))
        pic(name, cx - sz / 2 + lunge, foot - sz * 0.12 + bob, sz, sz, flip=e.face < 0, col=col)
        if q > 0 and self.fx_full:
            if melee:
                tt = min(1.0, (1 - q) * 1.6)
                a0, a1 = (30, 30 + 120 * tt) if e.face > 0 else (330 - 120 * tt, 330)
                Color(1, 0.9, 0.45, 0.95 * q) if e.hero else Color(1, 0.98, 0.8, 0.85 * q)
                Line(circle=(cx + e.face * sz * 0.38, foot + sz * 0.46, sz * (0.38 if e.hero else 0.32), a0, a1),
                     width=dp(2.6 if e.hero else 1.7))
            else:
                Color(1, 0.9, 0.5, q)
                Ellipse(pos=(cx + e.face * sz * 0.42 - dp(4), foot + sz * 0.5 - dp(4)), size=(dp(8), dp(8)))
        if e.hero or e.hp < e.maxhp:
            bw = sz * (0.8 if e.hero else 0.55)
            bh = dp(6) if e.hero else dp(4)
            by = foot + sz * 0.86
            bar(cx - bw / 2, by, bw, bh, e.hp / e.maxhp,
                (0.3, 0.9, 0.4, 1) if e.team == self.me else ((1, 0.65, 0.2, 1) if e.team == 2 else (0.95, 0.35, 0.3, 1)))
            if e.hero:
                pic(CREST[e.fac], cx - dp(10), by + bh + dp(1), dp(20), dp(20))

    def draw_fx(self, f, S, cam, gy):
        k = f['k']
        p = f['age'] / f['dur']
        x = (f.get('x', f.get('x0', 0)) - cam) * S
        if k == 'proj':
            x0, x1 = f['x0'], f['x1']
            arc = min(dp(40), abs(x1 - x0) * S * 0.12)
            px = (x0 + (x1 - x0) * p - cam) * S
            py = gy + dp(24) + math.sin(math.pi * p) * arc
            ang = math.degrees(math.atan2(arc * math.pi * math.cos(math.pi * p), (x1 - x0) * S))
            PushMatrix()
            Rotate(angle=ang, origin=(px, py + dp(3)))
            pic(f['tex'], px - dp(16), py, dp(32), dp(7))
            PopMatrix()
        elif k == 'hit':
            qh = (f['age'] - f['delay']) / 0.24
            if qh < 0 or qh > 1:
                return
            hy = gy + f['y'] * dp(LANE_DY) + dp(26)
            col = SPARK.get(f['fac'], (1, 0.9, 0.6))
            if self.fx_full:
                n = 8 if f['big'] else 5
                for i in range(n):
                    a = i * 6.2832 / n + f['seed']
                    r0 = dp(3) + dp(5) * qh
                    r1 = (dp(9) if not f['big'] else dp(14)) + (dp(13) if not f['big'] else dp(20)) * qh
                    Color(col[0], col[1], col[2], 1 - qh)
                    Line(points=[x + math.cos(a) * r0, hy + math.sin(a) * r0, x + math.cos(a) * r1, hy + math.sin(a) * r1],
                         width=dp(2.6 if f['big'] else 2))
            r = dp(7 if f['big'] else 5) * (1 - qh) + dp(2)
            Color(1, 1, 1, 1 - qh)
            Ellipse(pos=(x - r, hy - r), size=(r * 2, r * 2))
        elif k == 'num':
            qn = (f['age'] - f['delay']) / 0.7
            if qn < 0:
                return
            col = (1, 0.4, 0.35) if f['team'] == 1 else ((1, 0.8, 0.4) if f['team'] == 2 else (1, 1, 0.8))
            text('%d' % f['amt'], x, gy + f['y'] * dp(LANE_DY) + dp(50) + dp(20) * qn, dp(9.5),
                 (col[0], col[1], col[2], 1 - max(0.0, qn - 0.5) * 2))
        elif k == 'dmg':
            col = (1, 0.35, 0.3) if f['team'] == self.me else ((1, 0.75, 0.3) if f['hero'] else (1, 0.95, 0.6))
            text('-%d' % f['amt'], x, gy + f['y'] * dp(LANE_DY) + dp(52) + dp(26) * p, dp(13),
                 (col[0], col[1], col[2], 1 - max(0.0, p - 0.55) * 2.2))
        elif k == 'death':
            sz = f['r'] * 3.4 * S
            foot = gy + f['y'] * dp(LANE_DY)
            ang = f['face'] * 90 * min(1.0, p * 2.4)
            al = 1 - max(0.0, p - 0.45) * 1.8
            PushMatrix()
            Rotate(angle=ang, origin=(x, foot))
            pic(f['name'], x - sz / 2, foot - sz * 0.12, sz, sz, flip=f['face'] < 0, col=(1, 0.75, 0.75, max(0.0, al)))
            PopMatrix()
            Color(0.85, 0.85, 0.85, 0.45 * (1 - p))
            rr = dp(8) + dp(16) * p
            Ellipse(pos=(x - rr, foot + dp(6) + dp(10) * p - rr * 0.6), size=(rr * 2, rr * 1.2))
        elif k == 'ring':
            c = RING_COL.get(f['style'], (1, 1, 1))
            Color(c[0], c[1], c[2], 0.9 * (1 - p))
            r = f['r'] * S * (0.35 + 0.65 * p)
            Line(circle=(x, gy + dp(8), r), width=dp(2.5))
            Color(c[0], c[1], c[2], 0.18 * (1 - p))
            Ellipse(pos=(x - r, gy + dp(8) - r), size=(r * 2, r * 2))
        elif k == 'zap':
            xa, xb = (f['x0'] - cam) * S, (f['x1'] - cam) * S
            ya = gy + f['y0'] * dp(LANE_DY) + dp(34)
            yb = gy + f['y1'] * dp(LANE_DY) + dp(34)
            pts = []
            for i in range(7):
                u = i / 6.0
                jit = 0.0 if i in (0, 6) else (dp(7) if i % 2 else -dp(7))
                pts += [xa + (xb - xa) * u, ya + (yb - ya) * u + jit]
            al = 1 - p
            Color(0.5, 0.7, 1, 0.5 * al)
            Line(points=pts, width=dp(5))
            Color(1, 1, 0.75, al)
            Line(points=pts, width=dp(2))
        elif k == 'label':
            text(f['text'], x, gy + dp(112) + dp(26) * p, dp(13), (1, 0.95, 0.5, 1 - max(0.0, p - 0.6) * 2.5))

    # ---- interface de jeu
    def draw_hud(self, W, H, live):
        g = self.g
        me = self.me
        h = g.heroes[me]
        sd = g.side[me]
        sl, sr = dp(54), dp(14)
        topH = dp(58)
        # barre du haut
        Color(0.04, 0.06, 0.12, 0.78)
        Rectangle(pos=(0, H - topH), size=(W, topH))
        text('Or', sl, H - dp(20), dp(12), (0.9, 0.8, 0.4, 1), anchor='l')
        text(str(int(sd.gold)), sl, H - dp(40), dp(20), (1, 0.9, 0.35, 1), anchor='l')
        pop = g.pop(me)
        text('%d/%d' % (pop, C.POP_MAX), sl + dp(62), H - dp(40), dp(12), (0.8, 0.85, 0.95, 1), anchor='l', bold=False)
        # cartes d'unites
        cw, ch, gap = dp(64), dp(50), dp(5)
        x = sl + dp(104)
        y = H - topH + (topH - ch) / 2
        for kind in C.KINDS:
            st = g.stats[me][kind]
            afford = sd.gold >= st['cost'] and pop < C.POP_MAX
            rrect(x, y, cw, ch, (0.12, 0.16, 0.28, 0.95) if afford else (0.10, 0.11, 0.16, 0.95), dp(7))
            pic('ic_%s_%s_%d' % (g.facs[me], kind, me), x + (cw - dp(34)) / 2, y + dp(15), dp(34), dp(34))
            text(str(st['cost']), x + cw / 2, y + dp(8), dp(11), (1, 0.9, 0.35, 1) if afford else (0.7, 0.5, 0.4, 1))
            n = sd.queue.count(kind)
            if n:
                Color(0.9, 0.3, 0.2, 1)
                Ellipse(pos=(x + cw - dp(14), y + ch - dp(14)), size=(dp(16), dp(16)))
                text(str(n), x + cw - dp(6), y + ch - dp(6), dp(10))
            if sd.queue and sd.queue[0] == kind:
                bar(x + dp(4), y + dp(2), cw - dp(8), dp(3), sd.prod_t / st['time'], (0.4, 0.8, 1, 1))
            if live:
                self.reg('card_' + kind, 'r', x, y, cw, ch)
            x += cw + gap
        # pause
        pw = dp(42)
        px = W - sr - pw
        py = H - topH + (topH - pw) / 2
        rrect(px, py, pw, pw, (0.12, 0.16, 0.28, 0.95), dp(7))
        pic('i_pause', px + dp(7), py + dp(7), pw - dp(14), pw - dp(14))
        if live:
            self.reg('pause', 'r', px - dp(6), py - dp(6), pw + dp(12), pw + dp(12))
        # etat du heros
        hx = x + dp(8)
        hw = px - dp(14) - hx
        if hw > dp(90):
            bw_ = min(hw, dp(170))
            text('%s  Niv. %d' % (h.name, h.level), hx, H - dp(15), dp(12), (1, 0.95, 0.6, 1), anchor='l')
            bar(hx, H - dp(31), bw_, dp(9), h.hp / h.maxhp, (0.3, 0.9, 0.4, 1))
            bar(hx, H - dp(42), bw_, dp(5), C.hero_xp_frac(h), (0.35, 0.6, 1, 1))
            if h.dead:
                text('Retour dans %d s (%d or)' % (max(0, int(h.dead_t) + 1), C.HERO_REVIVE_COST), hx, H - dp(53),
                     dp(10), (1, 0.6, 0.5, 1), anchor='l')
            elif h.points > 0:
                text('%d point%s : touchez un +' % (h.points, 's' if h.points > 1 else ''), hx, H - dp(53), dp(10),
                     (1, 0.9, 0.35, 1), anchor='l')
        # objets du heros
        pw_ = min(hw, dp(170)) if hw > dp(90) else 0
        ix0 = hx + pw_ + dp(14)
        n_sl = len(h.items)
        sz_ = min(dp(40), (px - dp(10) - ix0 - dp(5) * (n_sl - 1)) / n_sl)
        if sz_ > dp(24):
            for i, key in enumerate(h.items):
                sx = ix0 + i * (sz_ + dp(5))
                sy = H - topH + (topH - sz_) / 2
                rrect(sx, sy, sz_, sz_, (0.12, 0.16, 0.28, 0.95), dp(6))
                if key:
                    it = C.ITEMS[key]
                    pic(it['icon'], sx + dp(3), sy + dp(3), sz_ - dp(6), sz_ - dp(6))
                    Color(0.5, 1, 0.5, 1) if it['use'] else Color(1, 0.85, 0.3, 1)
                    Line(rounded_rectangle=(sx, sy, sz_, sz_, dp(6)), width=dp(1.5))
                    if live and it['use']:
                        self.reg('slot_%d' % i, 'r', sx, sy, sz_, sz_)
                else:
                    Color(1, 1, 1, 0.14)
                    Line(rounded_rectangle=(sx, sy, sz_, sz_, dp(6)), width=dp(1))
        # mini-barre du couloir
        mw = min(dp(380), W * 0.42)
        mx = W / 2 - mw / 2
        my = H - topH - dp(14)
        Color(0, 0, 0, 0.5)
        Rectangle(pos=(mx - dp(3), my - dp(3)), size=(mw + dp(6), dp(12)))
        Color(0.3, 0.45, 0.3, 0.9)
        Rectangle(pos=(mx, my), size=(mw, dp(6)))
        mmx = (lambda x: mx + mw * (C.LENGTH - x) / C.LENGTH) if self.mirror else (lambda x: mx + mw * x / C.LENGTH)
        for u in g.units:
            Color(0.4, 0.8, 1, 1) if u.team == self.me else Color(1, 0.45, 0.4, 1)
            Rectangle(pos=(mmx(u.x) - dp(1.5), my), size=(dp(3), dp(6)))
        Color(1, 0.7, 0.2, 1)
        for m in g.mobs:
            Rectangle(pos=(mmx(m.x) - dp(1.5), my + dp(6)), size=(dp(3), dp(3)))
        for t in (0, 1):
            Color(0.2, 0.6, 1, 1) if t == self.me else Color(1, 0.3, 0.25, 1)
            Rectangle(pos=(mmx(g.bases[t].x) - dp(3), my - dp(2)), size=(dp(6), dp(10)))
            hh = g.heroes[t]
            if not hh.dead:
                Color(1, 0.9, 0.3, 1)
                Ellipse(pos=(mmx(hh.x) - dp(3.5), my - dp(0.5)), size=(dp(7), dp(7)))
        Color(1, 1, 1, 0.8)
        vx = (C.LENGTH - (max(0.0, self.cam) + VIEW_W)) if self.mirror else max(0.0, self.cam)
        Line(rectangle=(mx + mw * max(0.0, vx) / C.LENGTH, my - dp(2), mw * VIEW_W / C.LENGTH, dp(10)),
             width=dp(1))
        if g.time > C.SUDDEN_T and g.winner is None:
            text('Épuisement : les bases s\'affaiblissent', W / 2, my - dp(18), dp(11), (1, 0.55, 0.4, 1))
        # aide de depart
        if self.game_t < 12 and live and not self.mission:
            a = 1.0 if self.game_t < 8 else max(0.0, (12 - self.game_t) / 4)
            text('Pouce gauche : déplace le héros (haut, bas, gauche, droite)', W / 2, H * 0.60, dp(13), (1, 1, 1, a))
            text('Bouton rouge : attaque - cercles dorés : sorts (voir Aide)', W / 2, H * 0.60 - dp(20), dp(13),
                 (1, 1, 1, a))
            text('En haut : touche une unité pour la produire (appui long = 5)', W / 2, H * 0.60 - dp(40), dp(13),
                 (1, 1, 1, a))
            text('Touchez un + doré pour apprendre votre premier sort', W / 2, H * 0.60 - dp(60), dp(13), (1, 0.9, 0.4, a))
            text('Adversaire : %s' % C.FACTIONS[g.facs[1]]['name'], W / 2, H * 0.60 - dp(82), dp(13), (1, 0.6, 0.5, a))
        # attitudes
        ar = dp(46)
        ax = W - sr - ar
        ay = dp(14) + ar
        D = dp(100)
        sr_ = dp(35)
        xr = ax - D - sr_ - dp(10)
        xl = sl + dp(250)
        if live:
            self.reg('stickzone', 'r', 0, 0, xl, H * 0.5)
        n = len(C.STANCES)
        gp = dp(8)
        bw = max(dp(50), min(dp(104), (xr - xl - gp * (n - 1)) / n))
        bh = dp(42)
        x = xl + max(0.0, (xr - xl - (bw * n + gp * (n - 1))) / 2)
        for s in C.STANCES:
            on = sd.stance == s
            rrect(x, dp(12), bw, bh, (0.25, 0.32, 0.55, 0.95) if on else (0.08, 0.10, 0.18, 0.55), dp(8))
            if on:
                Color(1, 0.85, 0.3, 1)
                Line(rounded_rectangle=(x, dp(12), bw, bh, dp(8)), width=dp(1.8))
            pic(STANCE_ICON[s], x + (bw - dp(22)) / 2, dp(12) + bh - dp(25), dp(22), dp(22),
                col=(1, 1, 1, 1) if on else (1, 1, 1, 0.7))
            text(C.STANCE_NAMES[s], x + bw / 2, dp(12) + dp(9), dp(10), (1, 1, 1, 1) if on else (0.8, 0.85, 0.95, 1))
            if live:
                self.reg('stance_' + s, 'r', x, dp(8), bw, bh + dp(8))
            x += bw + gp
        if live and g.near_shop(0):
            self.button('shop', 'Boutique', (xl + xr) / 2, dp(12) + bh + dp(26), dp(130), dp(32), (0.55, 0.42, 0.1, 0.95), dp(13))
        # bouton d'attaque et sorts
        held = self.atk
        Color(0.75, 0.2, 0.15, 0.95) if held else Color(0.55, 0.14, 0.12, 0.85)
        Ellipse(pos=(ax - ar, ay - ar), size=(ar * 2, ar * 2))
        Color(1, 0.8, 0.5, 0.9)
        Line(circle=(ax, ay, ar), width=dp(2))
        pic('i_army', ax - ar * 0.42, ay - ar * 0.30, ar * 0.84, ar * 0.84)
        text('ATTAQUE', ax, ay - ar * 0.56, dp(11))
        if live:
            self.reg('atk', 'c', ax, ay, ar * 1.08)
        sp_pos = [(ax + D * math.cos(math.radians(an)), ay + D * math.sin(math.radians(an))) for an in (174, 127, 82)]
        sp_pos.append((ax - dp(166), ay + dp(96)))
        for i, (scx, scy) in enumerate(sp_pos):
            sp = h.spells[i]
            learned = sp['lv'] > 0
            ready = learned and sp['cdt'] <= 0 and not h.dead
            Color(0.10, 0.13, 0.24, 0.92)
            Ellipse(pos=(scx - sr_, scy - sr_), size=(sr_ * 2, sr_ * 2))
            pic(sp['icon'], scx - sr_ * 0.5, scy - sr_ * 0.30, sr_ * 1.0, sr_ * 1.0,
                col=(1, 1, 1, 1) if learned else (0.55, 0.55, 0.6, 0.85))
            if not learned:
                Color(0, 0, 0, 0.45)
                Ellipse(pos=(scx - sr_, scy - sr_), size=(sr_ * 2, sr_ * 2))
                if sp['ult'] and h.level < C.ULT_LEVEL:
                    text('Niv. %d' % C.ULT_LEVEL, scx, scy + sr_ * 0.2, dp(11), (1, 0.8, 0.5, 1))
            elif sp['cdt'] > 0 and sp['cd'] > 0:
                Color(0, 0, 0, 0.62)
                Ellipse(pos=(scx - sr_, scy - sr_), size=(sr_ * 2, sr_ * 2), angle_start=0,
                        angle_end=360.0 * sp['cdt'] / sp['cd'])
                text(str(int(sp['cdt']) + 1), scx, scy + sr_ * 0.18, dp(16))
            elif h.dead:
                Color(0, 0, 0, 0.5)
                Ellipse(pos=(scx - sr_, scy - sr_), size=(sr_ * 2, sr_ * 2))
            text(sp['short'], scx, scy - sr_ * 0.62, dp(8.5), (1, 1, 1, 1) if ready else (0.7, 0.75, 0.85, 1))
            for q in range(sp['maxlv']):
                px_ = scx + (q - (sp['maxlv'] - 1) / 2.0) * dp(9)
                Color(1, 0.85, 0.3, 1) if q < sp['lv'] else Color(0.3, 0.33, 0.42, 1)
                Ellipse(pos=(px_ - dp(2.6), scy + sr_ * 0.82 - dp(2.6)), size=(dp(5.2), dp(5.2)))
            if ready:
                Color(1, 0.85, 0.3, 1)
            elif learned:
                Color(0.5, 0.55, 0.65, 1)
            else:
                Color(0.28, 0.30, 0.38, 1)
            Line(circle=(scx, scy, sr_), width=dp(1.8))
            if live and learned:
                self.reg('spell_%d' % i, 'c', scx, scy, sr_ * 1.12)
            if g.can_learn(self.me, i):
                bx, by = scx + sr_ * 0.74, scy + sr_ * 0.74
                br = dp(13) + dp(2) * math.sin(self.t * 6)
                Color(0.95, 0.75, 0.15, 1)
                Ellipse(pos=(bx - br, by - br), size=(br * 2, br * 2))
                Color(0.2, 0.12, 0, 1)
                Line(circle=(bx, by, br), width=dp(1.4))
                text('+', bx, by, dp(18), (0.2, 0.1, 0, 1))
                if live:
                    self.reg('learn_%d' % i, 'c', bx, by, dp(21))
        # manette (deplacement dans toutes les directions)
        if self.stick:
            _, ox, oy = self.stick
            vx, vy = self.move, self.my
        else:
            ox, oy, vx, vy = sl + dp(110), dp(100), 0.0, 0.0
        Color(1, 1, 1, 0.16 if self.stick else 0.06)
        Ellipse(pos=(ox - dp(56), oy - dp(56)), size=(dp(112), dp(112)))
        Color(1, 1, 1, 0.35 if self.stick else 0.2)
        Line(circle=(ox, oy, dp(56)), width=dp(1.5))
        Color(1, 1, 1, 0.45 if self.stick else 0.22)
        Triangle(points=[ox - dp(46), oy, ox - dp(34), oy + dp(8), ox - dp(34), oy - dp(8)])
        Triangle(points=[ox + dp(46), oy, ox + dp(34), oy + dp(8), ox + dp(34), oy - dp(8)])
        Triangle(points=[ox, oy + dp(46), ox - dp(8), oy + dp(34), ox + dp(8), oy + dp(34)])
        Triangle(points=[ox, oy - dp(46), ox - dp(8), oy - dp(34), ox + dp(8), oy - dp(34)])
        Color(1, 1, 1, 0.55 if self.stick else 0.3)
        Ellipse(pos=(ox + vx * dp(34) - dp(22), oy + vy * dp(34) - dp(22)), size=(dp(44), dp(44)))
        if self.mission:
            self.draw_objectives(W, H)

    def draw_objectives(self, W, H):
        g, m = self.g, self.mission
        st = m.status(g)
        if not st:
            return
        x = dp(54)
        y = H - dp(98)
        text('Chapitre %s - %s' % (m.d['chapter'], m.d['title']), x, y + dp(14), dp(10), (1, 0.9, 0.5, 1), anchor='l')
        for txt, done in st:
            Color(0, 0, 0, 0.35)
            Rectangle(pos=(x - dp(4), y - dp(8)), size=(dp(262), dp(18)))
            Color(0.4, 1, 0.5, 1) if done else Color(1, 1, 1, 0.9)
            Line(rectangle=(x, y - dp(5), dp(11), dp(11)), width=dp(1.3))
            if done:
                Line(points=[x + dp(2), y, x + dp(5), y - dp(3), x + dp(10), y + dp(5)], width=dp(1.6))
            text(txt, x + dp(17), y, dp(10), (0.6, 1, 0.65, 1) if done else (1, 1, 1, 1), anchor='l', bold=False)
            y -= dp(21)

    # ---- ecrans
    def panel(self, W, H, w, h):
        Color(0, 0, 0, 0.55)
        Rectangle(pos=(0, 0), size=(W, H))
        x, y = (W - w) / 2, (H - h) / 2
        rrect(x, y, w, h, (0.07, 0.10, 0.20, 0.96), dp(14))
        Color(0.9, 0.75, 0.3, 1)
        Line(rounded_rectangle=(x, y, w, h, dp(14)), width=dp(2))
        return x, y

    def button(self, name, label, cx, cy, w, h, col=(0.16, 0.24, 0.46, 1), fs=None, on=False):
        x, y = cx - w / 2, cy - h / 2
        rrect(x, y, w, h, col, dp(10))
        if on:
            Color(1, 0.85, 0.3, 1)
            Line(rounded_rectangle=(x, y, w, h, dp(10)), width=dp(2))
        text(label, cx, cy, fs or dp(16))
        self.reg(name, 'r', x, y, w, h)

    def draw_menu(self, W, H):
        cam = self.t * 40.0
        self.backdrop(W, H, cam, H * 0.285, H * 0.50)
        Color(0, 0, 0, 0.35)
        Rectangle(pos=(0, 0), size=(W, H))
        e = dp(70)
        pic('em_kingdom', W * 0.5 - dp(190) - e, H * 0.60, e, e)
        pic('em_horde', W * 0.5 + dp(190), H * 0.60, e, e)
        text('Le Chemin des Rois', W / 2, H * 0.80, dp(38), (1, 0.92, 0.55, 1))
        text('Quatre peuples, une Couronne fêlée', W / 2, H * 0.69, dp(15), (0.9, 0.95, 1, 1))
        self.button('pvp', 'Partie PVP', W / 2, H * 0.575, dp(270), dp(46), (0.2, 0.5, 0.25, 1), dp(20))
        self.button('newcamp', 'Nouvelle campagne', W / 2, H * 0.575 - dp(54), dp(270), dp(46), (0.55, 0.38, 0.1, 1), dp(20))
        self.button('loadcamp', 'Charger campagne', W / 2, H * 0.575 - dp(108), dp(270), dp(46), (0.16, 0.30, 0.52, 1), dp(20))
        snd = self.app.snd
        self.button('help', 'Aide', W / 2 - dp(255), H * 0.12, dp(160), dp(36), (0.14, 0.18, 0.32, 1), dp(13))
        self.button('snd', 'Son : oui' if (snd.sound or snd.music_on) else 'Son : non', W / 2 - dp(85), H * 0.12,
                    dp(160), dp(36), (0.14, 0.18, 0.32, 1), dp(13))
        self.button('fxq', 'Effets : complets' if self.fx_full else 'Effets : réduits', W / 2 + dp(85), H * 0.12,
                    dp(160), dp(36), (0.14, 0.18, 0.32, 1), dp(12))
        self.button('log', 'Journal', W / 2 + dp(255), H * 0.12, dp(160), dp(36), (0.14, 0.18, 0.32, 1), dp(13))
        text('Jalon %s' % C.VERSION, dp(60), dp(26), dp(11), (0.8, 0.85, 0.95, 1), anchor='l', bold=False)

    def draw_select(self, W, H):
        self.backdrop(W, H, self.t * 40.0, H * 0.285, H * 0.50)
        Color(0, 0, 0, 0.55)
        Rectangle(pos=(0, 0), size=(W, H))
        text('Choisissez votre héros', W / 2, H - dp(30), dp(24), (1, 0.92, 0.55, 1))
        nf = len(C.FACTION_ORDER)
        tw, tg = min(dp(200), (W - dp(54) - dp(20) - dp(8) * (nf - 1)) / nf), dp(8)
        tx0 = dp(54) + (W - dp(54) - (nf * tw + (nf - 1) * tg)) / 2
        for i, fac in enumerate(C.FACTION_ORDER):
            self.button('fac_' + fac, C.FACTIONS[fac]['name'], tx0 + i * (tw + tg) + tw / 2, H - dp(76), tw, dp(36),
                        (0.16, 0.24, 0.46, 1), dp(12), on=self.sel_fac == fac)
        heroes = C.HEROES[self.sel_fac]
        gap = dp(12)
        cw = min(dp(285), (W - dp(110) - 2 * gap) / 3)
        x0 = dp(54) + (W - dp(54) - (3 * cw + 2 * gap)) / 2
        ch, y0 = dp(252), dp(62)
        for i, hd in enumerate(heroes):
            x = x0 + i * (cw + gap)
            rrect(x, y0, cw, ch, (0.07, 0.10, 0.20, 0.95), dp(12))
            Color(0.9, 0.75, 0.3, 1)
            Line(rounded_rectangle=(x, y0, cw, ch, dp(12)), width=dp(1.6))
            pic('ic_%s_%s_0' % (self.sel_fac, hd['icon']), x + dp(8), y0 + ch - dp(92), dp(84), dp(84))
            text(hd['name'], x + dp(98), y0 + ch - dp(26), dp(17), (1, 0.92, 0.55, 1), anchor='l')
            text(hd['role'], x + dp(98), y0 + ch - dp(47), dp(11), (0.8, 0.9, 1, 1), anchor='l', bold=False)
            text('%s - %d PV' % ('mêlée' if hd['rng'] <= 60 else 'à distance', hd['hp']), x + dp(98), y0 + ch - dp(64),
                 dp(10), (0.7, 0.85, 0.7, 1), anchor='l', bold=False)
            text(hd['blurb'], x + dp(12), y0 + ch - dp(112), dp(9.5), (0.9, 0.93, 1, 1), anchor='l', bold=False,
                 wrap=cw - dp(24), halign='left')
            yy = y0 + dp(78)
            for sp in list(hd['spells']) + [hd['ultimate']]:
                pic(sp['icon'], x + dp(12), yy - dp(10), dp(20), dp(20))
                ult = sp is hd['ultimate']
                text(sp['name'] + (' (ultime)' if ult else ''), x + dp(38), yy, dp(9.5),
                     (1, 0.85, 0.4, 1) if ult else (1, 1, 1, 1), anchor='l', bold=False)
                yy -= dp(19)
            self.reg('pick_%d' % i, 'r', x, y0, cw, ch)
        self.button('sback', 'Retour', dp(54) + dp(80), dp(30), dp(150), dp(34), (0.14, 0.18, 0.32, 1), dp(13))

    # ---- partie PVP
    def draw_pvp(self, W, H):
        self.backdrop(W, H, self.t * 40.0, H * 0.285, H * 0.50)
        Color(0, 0, 0, 0.55)
        Rectangle(pos=(0, 0), size=(W, H))
        text('Partie PVP', W / 2, H - dp(34), dp(26), (1, 0.92, 0.55, 1))
        text("Difficulté de l'ordinateur", W / 2, H * 0.68, dp(13), (0.85, 0.9, 1, 1), bold=False)
        for i in range(3):
            self.button('d%d' % i, DIFF_NAMES[i], W / 2 + (i - 1) * dp(118), H * 0.60, dp(108), dp(38),
                        (0.16, 0.24, 0.46, 1), dp(14), on=self.diff == i)
        self.button('vscpu', "Contre l'ordinateur", W / 2, H * 0.43, dp(340), dp(52), (0.2, 0.5, 0.25, 1), dp(20))
        self.button('vsplayer', 'Contre un joueur (2 téléphones)', W / 2, H * 0.27, dp(340), dp(52), (0.55, 0.38, 0.1, 1), dp(17))
        self.button('pback', 'Retour', dp(54) + dp(80), dp(30), dp(150), dp(34), (0.14, 0.18, 0.32, 1), dp(13))

    # ---- partie à deux téléphones
    def mp_backdrop(self, W, H, title):
        self.backdrop(W, H, self.t * 30.0, H * 0.285, H * 0.50)
        Color(0, 0, 0, 0.62)
        Rectangle(pos=(0, 0), size=(W, H))
        text(title, W / 2, H - dp(32), dp(24), (1, 0.92, 0.55, 1))

    def mp_back(self, name='mpback', label='Retour'):
        self.button(name, label, dp(54) + dp(80), dp(30), dp(150), dp(34), (0.14, 0.18, 0.32, 1), dp(13))

    def draw_mp(self, W, H):
        self.mp_backdrop(W, H, 'Contre un joueur')
        text('Les deux téléphones doivent être sur le même Wi-Fi,', W / 2, H * 0.74, dp(12), (0.85, 0.9, 1, 1), bold=False)
        text("ou l'un en partage de connexion et l'autre connecté dessus.", W / 2, H * 0.74 - dp(18), dp(12),
             (0.85, 0.9, 1, 1), bold=False)
        self.button('mphost', 'Créer une partie', W / 2, H * 0.52, dp(300), dp(52), (0.2, 0.5, 0.25, 1), dp(20))
        self.button('mpjoin', 'Rejoindre une partie', W / 2, H * 0.52 - dp(66), dp(300), dp(52), (0.16, 0.30, 0.52, 1), dp(20))
        if self.mp_msg:
            text(self.mp_msg, W / 2, H * 0.17, dp(11), (1, 0.6, 0.5, 1), bold=False)
        self.mp_back()

    def draw_mphost(self, W, H):
        self.mp_backdrop(W, H, 'Partie créée')
        ips = getattr(self, 'mp_ips', None) or ['?']
        text('Votre adresse sur le réseau', W / 2, H * 0.68, dp(12), (0.85, 0.9, 1, 1), bold=False)
        text('   '.join(ips[:2]), W / 2, H * 0.58, dp(30), (1, 0.9, 0.4, 1))
        text("L'autre joueur choisit « Rejoindre une partie » : votre partie apparaît toute seule,", W / 2, H * 0.44,
             dp(11), (0.85, 0.9, 1, 1), bold=False)
        text("sinon il tape cette adresse.", W / 2, H * 0.44 - dp(16), dp(11), (0.85, 0.9, 1, 1), bold=False)
        dots = '.' * (1 + int(self.t * 2) % 3)
        text("En attente d'un joueur" + dots, W / 2, H * 0.27, dp(15), (0.7, 0.95, 0.7, 1), bold=False)
        text('Vous : %s' % C.FACTIONS[self.sel_fac]['name'], W / 2, H * 0.18, dp(11), (0.8, 0.88, 1, 1), bold=False)
        self.mp_back('mpcancel', 'Annuler')

    def draw_mpjoin(self, W, H):
        self.mp_backdrop(W, H, 'Rejoindre une partie')
        lx = W * 0.27
        text('Parties trouvées', lx, H - dp(66), dp(13), (0.85, 0.9, 1, 1), bold=False)
        hosts = self.mp_finder.hosts() if self.mp_finder else []
        if not hosts:
            text('Recherche en cours...', lx, H * 0.62, dp(13), (0.7, 0.95, 0.7, 1), bold=False)
            text("Si rien n'apparaît, tapez l'adresse", lx, H * 0.62 - dp(22), dp(10.5), (0.8, 0.85, 0.95, 1), bold=False)
            text("affichée sur l'autre téléphone.", lx, H * 0.62 - dp(38), dp(10.5), (0.8, 0.85, 0.95, 1), bold=False)
        for i, (ip, name, _port) in enumerate(hosts[:3]):
            self.button('mpj_%d' % i, '%s  (%s)' % (name, ip), lx, H - dp(100) - i * dp(52), dp(300), dp(44), (0.2, 0.5, 0.25, 1), dp(13))
        # adresse tapée à la main
        kx, ky = W * 0.70, H - dp(84)
        rrect(kx - dp(110), ky - dp(20), dp(220), dp(40), (0.06, 0.08, 0.16, 0.95), dp(8))
        text(self.mp_ip or 'adresse IP', kx, ky, dp(18), (1, 1, 1, 1) if self.mp_ip else (0.5, 0.55, 0.65, 1))
        keys = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '.', '0', 'del']
        for i, k in enumerate(keys):
            cx = kx + (i % 3 - 1) * dp(60)
            cy = ky - dp(50) - (i // 3) * dp(40)
            self.button('k_' + k, '<' if k == 'del' else k, cx, cy, dp(54), dp(34), (0.16, 0.24, 0.46, 1), dp(16))
        self.button('mpgo', 'Se connecter', kx, ky - dp(50) - 4 * dp(40) - dp(6), dp(220), dp(38), (0.2, 0.5, 0.25, 1), dp(15))
        if self.mp_msg:
            text(self.mp_msg, lx, dp(86), dp(11), (1, 0.6, 0.5, 1), bold=False, wrap=W * 0.4, halign='center')
        self.mp_back('mpcancel', 'Annuler')

    def draw_mpconn(self, W, H):
        self.mp_backdrop(W, H, 'Connexion')
        dots = '.' * (1 + int(self.t * 2) % 3)
        text('Connexion à %s%s' % (self.mp_ip, dots), W / 2, H * 0.55, dp(17), (0.85, 0.95, 1, 1), bold=False)
        text("Attente de l'hôte : la partie démarre toute seule.", W / 2, H * 0.55 - dp(28), dp(12), (0.8, 0.88, 1, 1), bold=False)
        self.mp_back('mpcancel', 'Annuler')

    def draw_mpend(self, W, H):
        self.mp_backdrop(W, H, 'Partie interrompue')
        text(self.notice or 'La partie est terminée.', W / 2, H * 0.55, dp(17), (1, 0.85, 0.5, 1))
        self.button('mpmenu', 'Menu', W / 2, H * 0.34, dp(240), dp(46), (0.16, 0.24, 0.46, 1), dp(16))

    # ---- emplacements de sauvegarde (nouvelle campagne / charger campagne)
    def draw_slots(self, W, H, mode, y_top):
        saves = self.store.list()
        gap = dp(12)
        cw = min(dp(250), (W - dp(110) - 2 * gap) / 3)
        ch = max(dp(120), min(dp(170), y_top - dp(56)))
        x0 = (W - (3 * cw + 2 * gap)) / 2
        y0 = max(dp(56), y_top - ch)
        for i, sv in enumerate(saves):
            x = x0 + i * (cw + gap)
            cx = x + cw / 2
            rrect(x, y0, cw, ch, (0.07, 0.10, 0.20, 0.95) if sv else (0.10, 0.12, 0.20, 0.8), dp(12))
            Color(0.9, 0.75, 0.3, 1) if sv else Color(0.4, 0.45, 0.6, 1)
            Line(rounded_rectangle=(x, y0, cw, ch, dp(12)), width=dp(1.6))
            text('Emplacement %d' % (i + 1), cx, y0 + ch - dp(20), dp(13), (1, 0.92, 0.55, 1))
            if sv is None:
                text('Vide', cx, y0 + ch / 2 + dp(6), dp(17), (0.65, 0.7, 0.82, 1))
                if mode == 'new':
                    text('Toucher pour commencer', cx, y0 + ch / 2 - dp(18), dp(10.5), (0.7, 0.95, 0.7, 1), bold=False)
            else:
                nxt = S.next_mission(sv)
                fac = K.CHAPTERS[K.MISSION_BY_ID[nxt]['chapter'] - 1]['fac'] if nxt else 'kingdom'
                pic('em_' + fac, cx - dp(21), y0 + ch - dp(68), dp(42), dp(42))
                l1, l2 = S.summary(sv)
                text(l1, cx, y0 + ch - dp(84), dp(10.5), (1, 1, 1, 1), wrap=cw - dp(16), halign='center')
                text(l2, cx, y0 + ch - dp(102), dp(10), (0.8, 0.88, 1, 1), bold=False)
                text('Difficulté : %s' % DIFF_NAMES[sv['diff']], cx, y0 + ch - dp(118), dp(10), (1, 0.85, 0.4, 1), bold=False)
                if mode == 'new':
                    text('Toucher pour écraser', cx, y0 + dp(14), dp(10), (1, 0.55, 0.5, 1), bold=False)
            self.reg('sv_%d' % i, 'r', x, y0, cw, ch)
            if mode == 'load' and sv:
                self.button('sd_%d' % i, 'Supprimer', cx, y0 + dp(22), cw - dp(60), dp(28), (0.45, 0.16, 0.16, 1), dp(11))

    def draw_newcamp(self, W, H):
        self.backdrop(W, H, self.t * 30.0, H * 0.285, H * 0.50)
        Color(0, 0, 0, 0.6)
        Rectangle(pos=(0, 0), size=(W, H))
        text('Nouvelle campagne', W / 2, H - dp(32), dp(24), (1, 0.92, 0.55, 1))
        text('1 - Difficulté', W / 2, H - dp(62), dp(12), (0.85, 0.9, 1, 1), bold=False)
        for i in range(3):
            self.button('nd%d' % i, DIFF_NAMES[i], W / 2 + (i - 1) * dp(118), H - dp(90), dp(108), dp(36),
                        (0.16, 0.24, 0.46, 1), dp(14), on=self.new_diff == i)
        desc = ("Un ennemi indulgent : idéal pour suivre l'histoire.",
                "Dès l'acte II : vagues plus nombreuses (+20 %) et héros adverse plus fort.",
                "Dès l'acte II : vagues +40 %, héros et économie adverses renforcés.")
        text(desc[self.new_diff], W / 2, H - dp(120), dp(10.5), (0.75, 0.95, 0.75, 1), bold=False)
        text('2 - Emplacement', W / 2, H - dp(144), dp(12), (0.85, 0.9, 1, 1), bold=False)
        self.draw_slots(W, H, 'new', H - dp(156))
        self.button('nback', 'Retour', dp(54) + dp(80), dp(30), dp(150), dp(34), (0.14, 0.18, 0.32, 1), dp(13))

    def draw_loadcamp(self, W, H):
        self.backdrop(W, H, self.t * 30.0, H * 0.285, H * 0.50)
        Color(0, 0, 0, 0.6)
        Rectangle(pos=(0, 0), size=(W, H))
        text('Charger campagne', W / 2, H - dp(32), dp(24), (1, 0.92, 0.55, 1))
        text('Choisissez la sauvegarde à reprendre', W / 2, H - dp(62), dp(12), (0.85, 0.9, 1, 1), bold=False)
        self.draw_slots(W, H, 'load', H - dp(80))
        if not any(self.store.list()):
            text("Aucune sauvegarde : commencez par « Nouvelle campagne ».", W / 2, dp(80), dp(12), (1, 0.85, 0.4, 1), bold=False)
        self.button('lcback', 'Retour', dp(54) + dp(80), dp(30), dp(150), dp(34), (0.14, 0.18, 0.32, 1), dp(13))

    def draw_confirm(self, W, H):
        c = self.confirm or {}
        self.backdrop(W, H, self.t * 30.0, H * 0.285, H * 0.50)
        x, y = self.panel(W, H, dp(430), dp(210))
        if c.get('kind') == 'delete':
            text('Supprimer la sauvegarde ?', W / 2, y + dp(172), dp(19), (1, 0.6, 0.55, 1))
            text("Emplacement %d : la progression sera perdue." % (c.get('slot', 0) + 1), W / 2, y + dp(138), dp(12),
                 (0.9, 0.93, 1, 1), bold=False)
        else:
            text("Écraser la sauvegarde ?", W / 2, y + dp(172), dp(19), (1, 0.6, 0.55, 1))
            text("L'emplacement %d sera remplacé par une nouvelle campagne (%s)." % (c.get('slot', 0) + 1, DIFF_NAMES[self.new_diff]),
                 W / 2, y + dp(138), dp(11), (0.9, 0.93, 1, 1), bold=False, wrap=dp(390))
        self.button('cfno', 'Annuler', W / 2 - dp(100), y + dp(50), dp(160), dp(44), (0.14, 0.18, 0.32, 1), dp(15))
        self.button('cfyes', 'Confirmer', W / 2 + dp(100), y + dp(50), dp(160), dp(44), (0.5, 0.18, 0.18, 1), dp(15))

    # ---- campagne : progression linéaire (du premier au dernier chapitre)
    def draw_campaign(self, W, H):
        self.backdrop(W, H, self.t * 30.0, H * 0.285, H * 0.50)
        Color(0, 0, 0, 0.6)
        Rectangle(pos=(0, 0), size=(W, H))
        sv = self.camp or dict(diff=0, done=[])
        nxt = S.next_mission(sv)
        text('Campagne : La Couronne fêlée', W / 2, H - dp(24), dp(20), (1, 0.92, 0.55, 1))
        text('Emplacement %d  -  Difficulté : %s' % ((self.slot or 0) + 1, DIFF_NAMES[sv['diff']]), W / 2, H - dp(44), dp(10.5),
             (0.8, 0.88, 1, 1), bold=False)
        n = len(K.CHAPTERS)
        gap = dp(10)
        cw = (W - dp(54) - dp(16) - gap * (n - 1)) / n
        x0 = dp(54) + dp(8)
        for i, ch in enumerate(K.CHAPTERS):
            x = x0 + i * (cw + gap)
            top = H - dp(58)
            rrect(x, top - dp(112), cw, dp(112), (0.07, 0.10, 0.20, 0.95), dp(10))
            pic('em_' + ch['fac'], x + dp(6), top - dp(50), dp(44), dp(44))
            text('Chapitre %d' % ch['id'], x + dp(56), top - dp(14), dp(10), (0.8, 0.85, 0.95, 1), anchor='l', bold=False)
            text(ch['era'], x + dp(56), top - dp(30), dp(10.5), (1, 0.85, 0.4, 1), anchor='l')
            text(ch['title'], x + dp(6), top - dp(62), dp(11.5), (1, 1, 1, 1), anchor='l', wrap=cw - dp(12), halign='left')
            text(ch['teach'], x + dp(6), top - dp(96), dp(8.5), (0.7, 0.85, 0.7, 1), anchor='l', bold=False, wrap=cw - dp(12),
                 halign='left')
            y = top - dp(120)
            for mid in [m['id'] for m in K.MISSIONS if m['chapter'] == ch['id']]:
                md = K.MISSION_BY_ID[mid]
                done = mid in sv['done']
                cur = mid == nxt
                col = (0.18, 0.30, 0.22, 1) if done else ((0.16, 0.24, 0.46, 1) if cur else (0.10, 0.12, 0.20, 0.85))
                rrect(x, y - dp(48), cw, dp(48), col, dp(9))
                if cur:
                    Color(1, 0.85, 0.3, 1)
                    Line(rounded_rectangle=(x, y - dp(48), cw, dp(48), dp(9)), width=dp(2))
                dim = done or cur
                text(md['title'] if dim else '???', x + dp(8), y - dp(16), dp(10.5), (1, 1, 1, 1) if dim else (0.5, 0.55, 0.65, 1),
                     anchor='l', wrap=cw - dp(40), halign='left')
                text('%s  -  %s' % (mid, md['year']) if dim else mid, x + dp(8), y - dp(35), dp(9),
                     (0.8, 0.88, 1, 1) if dim else (0.45, 0.5, 0.6, 1), anchor='l', bold=False)
                if done:
                    pic('i_ok', x + cw - dp(30), y - dp(38), dp(24), dp(24))
                if cur:
                    self.reg('ccont', 'r', x, y - dp(48), cw, dp(48))
                y -= dp(56)
        self.button('cback', 'Menu', dp(54) + dp(80), dp(26), dp(150), dp(34), (0.14, 0.18, 0.32, 1), dp(13))
        text('%d / %d missions accomplies' % (len(sv['done']), len(K.MISSIONS)), W / 2, dp(26), dp(11),
             (0.8, 0.88, 1, 1), bold=False)
        if nxt:
            self.button('ccont', 'Continuer' if sv['done'] else 'Commencer', W - dp(130), dp(26), dp(200), dp(40),
                        (0.2, 0.5, 0.25, 1), dp(16))
        else:
            text('Campagne terminée !', W - dp(130), dp(26), dp(15), (1, 0.9, 0.5, 1))

    def draw_brief(self, W, H):
        md = K.MISSION_BY_ID[self.brief_id]
        ch = K.CHAPTERS[md['chapter'] - 1]
        self.backdrop(W, H, self.t * 30.0, H * 0.285, H * 0.50)
        Color(0, 0, 0, 0.6)
        Rectangle(pos=(0, 0), size=(W, H))
        bw, bh = min(W - dp(120), dp(640)), dp(330)
        x, y = (W + dp(54) - bw) / 2, (H - bh) / 2
        rrect(x, y, bw, bh, (0.07, 0.10, 0.20, 0.97), dp(14))
        Color(0.9, 0.75, 0.3, 1)
        Line(rounded_rectangle=(x, y, bw, bh, dp(14)), width=dp(2))
        pic('em_' + ch['fac'], x + dp(16), y + bh - dp(74), dp(58), dp(58))
        text('%s - %s' % (md['id'], md['title']), x + dp(86), y + bh - dp(30), dp(20), (1, 0.92, 0.55, 1), anchor='l')
        text('%s  -  Chapitre %d : %s' % (md['year'], ch['id'], ch['title']), x + dp(86), y + bh - dp(54), dp(11),
             (0.8, 0.88, 1, 1), anchor='l', bold=False)
        hero = C.HEROES[md['fac']][md['hero']]
        text('Vous jouez : %s (%s)  -  Adversaire : %s' % (hero['name'], C.FACTIONS[md['fac']]['name'],
                                                          C.FACTIONS[md['enemy']]['name']),
             x + dp(18), y + bh - dp(96), dp(11), (1, 1, 1, 1), anchor='l')
        text(md['intro'][0][1], x + dp(18), y + bh - dp(160), dp(10.5), (0.9, 0.93, 1, 1), anchor='l', bold=False,
             wrap=bw - dp(36), halign='left')
        text('Vous allez apprendre :', x + dp(18), y + dp(100), dp(11), (1, 0.85, 0.4, 1), anchor='l')
        text(md['teach'], x + dp(18), y + dp(78), dp(12), (0.7, 1, 0.75, 1), anchor='l')
        self.button('bgo', 'Commencer', x + bw / 2 + dp(90), y + dp(34), dp(160), dp(42), (0.2, 0.5, 0.25, 1), dp(16))
        self.button('bback', 'Retour', x + bw / 2 - dp(90), y + dp(34), dp(140), dp(42), (0.14, 0.18, 0.32, 1), dp(14))

    def draw_dialog(self, W, H):
        if not self.dlg:
            return
        who, line = self.dlg[min(self.dlg_i, len(self.dlg) - 1)]
        Color(0, 0, 0, 0.35)
        Rectangle(pos=(0, 0), size=(W, H))
        bw = min(W - dp(110), dp(660))
        bh = dp(150)
        x, y = (W + dp(54) - bw) / 2, dp(16)
        rrect(x, y, bw, bh, (0.06, 0.08, 0.17, 0.97), dp(14))
        Color(0.9, 0.75, 0.3, 1)
        Line(rounded_rectangle=(x, y, bw, bh, dp(14)), width=dp(2))
        pic(K.SPEAKERS.get(who, 'i_star'), x + dp(14), y + bh - dp(76), dp(62), dp(62))
        text(who, x + dp(90), y + bh - dp(24), dp(15), K.SPEAKER_COLORS.get(who, (1, 0.9, 0.45, 1)), anchor='l')
        words = line.split(' ')
        shown = int((self.t - self.dlg_t0) * DLG_WORDS_PER_S) + 1
        done = shown >= len(words)
        text(line if done else ' '.join(words[:shown]), x + dp(90), y + bh - dp(48), dp(11.5), (1, 1, 1, 1), anchor='l',
             bold=False, wrap=bw - dp(110), halign='left')
        text('%d/%d  -  %s' % (self.dlg_i + 1, len(self.dlg), 'Touchez pour continuer' if done else 'Touchez pour tout afficher'),
             x + bw - dp(14), y + dp(14), dp(9), (0.75, 0.85, 1, 1), anchor='r', bold=False)
        self.reg('dlg', 'r', 0, 0, W, H)
        if len(self.dlg) > 1:
            self.button('dskip', 'Passer', x + bw - dp(48), y + bh + dp(18), dp(84), dp(26), (0.14, 0.18, 0.32, 0.95), dp(11))

    def dialog_done(self):
        self.dlg = []
        if self.after_dlg == 'mend':
            self.finish_mission()
        else:
            self.state = 'game'

    # ---- cartes d'acte, fin d'acte et résumé
    def draw_card_bg(self, W, H, fac):
        Color(0.02, 0.03, 0.08, 1)
        Rectangle(pos=(0, 0), size=(W, H))
        r, g, b = SPARK.get(fac, (1, 0.85, 0.4))
        for i in range(8):                       # halo de la couleur du peuple, derrière l'emblème
            Color(r, g, b, 0.035)
            d = dp(60) + i * dp(34)
            Ellipse(pos=(W / 2 - d, H * 0.74 - d * 0.7), size=(2 * d, 1.4 * d))
        return r, g, b

    def draw_actcard(self, W, H):
        md = K.MISSION_BY_ID[self.brief_id]
        ch = K.CHAPTERS[md['chapter'] - 1]
        k = self.t - self.card_t0
        fade = lambda d: max(0.0, min(1.0, (k - d) / 0.8))
        r, g, b = self.draw_card_bg(W, H, ch['fac'])
        pic('em_' + ch['fac'], W / 2 - dp(46), H * 0.74 - dp(46), dp(92), dp(92), col=(1, 1, 1, fade(0.0)))
        text('ACTE %s' % ('I', 'II', 'III', 'IV')[ch['id'] - 1], W / 2, H * 0.57, dp(14), (r, g, b, 1), alpha=fade(0.6))
        text(ch['title'], W / 2, H * 0.47, dp(34), (1, 0.92, 0.55, 1), alpha=fade(1.0))
        text(ch['era'].split(' - ')[-1], W / 2, H * 0.385, dp(13), (0.85, 0.9, 1, 1), bold=False, alpha=fade(1.4))
        text(ch['card'], W / 2, H * 0.27, dp(13), (0.9, 0.93, 1, 1), bold=False, wrap=min(W - dp(140), dp(560)), alpha=fade(2.0))
        text('Touchez pour continuer', W / 2, dp(26), dp(10), (0.7, 0.8, 1, 1), bold=False,
             alpha=fade(3.0) * (0.55 + 0.45 * abs(math.sin(self.t * 2.0))))
        self.reg('card', 'r', 0, 0, W, H)

    def draw_actend(self, W, H):
        mid = self.mission.mid
        ch = K.CHAPTERS[K.MISSION_BY_ID[mid]['chapter'] - 1]
        nxt = K.next_id(mid)
        k = self.t - self.card_t0
        fade = lambda d: max(0.0, min(1.0, (k - d) / 0.8))
        r, g, b = self.draw_card_bg(W, H, ch['fac'])
        pic('em_' + ch['fac'], W / 2 - dp(36), H * 0.78 - dp(36), dp(72), dp(72), col=(1, 1, 1, fade(0.0)))
        text("Fin de la campagne" if not nxt else "Fin de l'acte %s" % ('I', 'II', 'III', 'IV')[ch['id'] - 1],
             W / 2, H * 0.60, dp(26), (1, 0.92, 0.55, 1), alpha=fade(0.5))
        text(ch['epilogue'], W / 2, H * 0.43, dp(13), (0.9, 0.93, 1, 1), bold=False, wrap=min(W - dp(140), dp(580)), alpha=fade(1.2))
        if nxt:
            nch = K.CHAPTERS[K.MISSION_BY_ID[nxt]['chapter'] - 1]
            text('À suivre : acte %s, %s' % (('I', 'II', 'III', 'IV')[nch['id'] - 1], nch['title']), W / 2, H * 0.22, dp(14),
                 (r, g, b, 1), alpha=fade(2.4))
        else:
            sv = self.camp or dict(diff=0, done=[])
            text('Difficulté : %s  -  %d missions accomplies' % (DIFF_NAMES[sv['diff']], len(sv['done'])), W / 2, H * 0.25, dp(12),
                 (1, 0.85, 0.4, 1), bold=False, alpha=fade(2.2))
            text("Merci d'avoir parcouru le Chemin des Rois.", W / 2, H * 0.17, dp(13), (0.85, 0.95, 1, 1), alpha=fade(2.8))
        text('Touchez pour continuer', W / 2, dp(24), dp(10), (0.7, 0.8, 1, 1), bold=False,
             alpha=fade(3.2) * (0.55 + 0.45 * abs(math.sin(self.t * 2.0))))
        self.reg('card', 'r', 0, 0, W, H)

    def draw_recap(self, W, H):
        sv = self.camp or dict(diff=0, done=[])
        self.backdrop(W, H, self.t * 30.0, H * 0.285, H * 0.50)
        x, y = self.panel(W, H, dp(560), dp(250))
        text('Précédemment', W / 2, y + dp(214), dp(22), (1, 0.92, 0.55, 1))
        text('Emplacement %d  -  Difficulté : %s  -  %d / %d missions' % ((self.slot or 0) + 1, DIFF_NAMES[sv['diff']], len(sv['done']),
                                                                       len(K.MISSIONS)), W / 2, y + dp(188), dp(10.5), (0.8, 0.88, 1, 1), bold=False)
        text(K.recap_of(sv) or '', W / 2, y + dp(130), dp(13), (1, 1, 1, 1), bold=False, wrap=dp(500))
        self.button('rcont', 'Continuer', W / 2, y + dp(40), dp(220), dp(44), (0.2, 0.5, 0.25, 1), dp(16))

    def draw_mend(self, W, H):
        m = self.mission
        win = bool(m and m.won)
        x, y = self.panel(W, H, dp(360), dp(280))
        text('Mission accomplie !' if win else 'Mission échouée', W / 2, y + dp(240), dp(24),
             (0.5, 1, 0.5, 1) if win else (1, 0.5, 0.45, 1))
        if m:
            text('%s - %s' % (m.mid, m.d['title']), W / 2, y + dp(206), dp(12), (0.85, 0.9, 1, 1), bold=False)
        if win:
            nxt = K.next_id(m.mid)
            if nxt:
                self.button('mnext', 'Mission suivante', W / 2, y + dp(145), dp(240), dp(46), (0.2, 0.5, 0.25, 1))
            else:
                text('La Couronne fêlée : fin de la campagne.', W / 2, y + dp(150), dp(12), (1, 0.9, 0.5, 1))
        else:
            self.button('mretry', 'Réessayer', W / 2, y + dp(145), dp(240), dp(46), (0.2, 0.5, 0.25, 1))
        self.button('mmenu', 'Campagne', W / 2, y + dp(82), dp(240), dp(42), (0.16, 0.24, 0.46, 1), dp(14))

    def draw_shop(self, W, H):
        g = self.g
        x, y = self.panel(W, H, dp(580), dp(400))
        text('Boutique', W / 2, y + dp(376), dp(20), (1, 0.92, 0.55, 1))
        text('Or : %d' % int(g.side[self.me].gold), x + dp(560), y + dp(376), dp(14), (1, 0.9, 0.35, 1), anchor='r')
        used = sum(1 for i in g.heroes[self.me].items if i)
        text('Objets portés : %d/%d' % (used, C.INV_SLOTS), x + dp(20), y + dp(376), dp(11), (0.8, 0.85, 0.95, 1),
             anchor='l', bold=False)
        row_h = dp(58)
        yy = y + dp(330)
        for key in C.ITEM_ORDER:
            it = C.ITEMS[key]
            can = g.can_buy(self.me, key)
            rx, ry, rw, rh = x + dp(16), yy - row_h / 2 + dp(4), dp(548), row_h - dp(6)
            rrect(rx, ry, rw, rh, (0.16, 0.24, 0.46, 1) if can else (0.10, 0.12, 0.2, 1), dp(8))
            pic(it['icon'], x + dp(24), yy - dp(20), dp(40), dp(40), col=(1, 1, 1, 1) if can else (1, 1, 1, 0.45))
            text(it['name'] + ('  (consommable)' if it['use'] else '  (permanent)'), x + dp(74), yy + dp(12), dp(12),
                 (1, 1, 1, 1) if can else (0.7, 0.75, 0.85, 1), anchor='l')
            text(it['desc'], x + dp(74), yy - dp(8), dp(9.5), (0.88, 0.92, 1, 1) if can else (0.6, 0.65, 0.75, 1),
                 anchor='l', bold=False, wrap=dp(400), halign='left')
            text('%d or' % it['cost'], x + dp(552), yy, dp(14), (1, 0.9, 0.35, 1) if can else (0.6, 0.5, 0.35, 1),
                 anchor='r')
            self.reg('buy_' + key, 'r', rx, ry, rw, rh)
            yy -= row_h
        self.button('sclose', 'Fermer', W / 2, y + dp(28), dp(180), dp(38), (0.16, 0.24, 0.46, 1), dp(14))

    def draw_pause(self, W, H):
        x, y = self.panel(W, H, dp(300), dp(310))
        text('Pause', W / 2, y + dp(275), dp(24), (1, 0.92, 0.55, 1))
        self.button('resume', 'Reprendre', W / 2, y + dp(220), dp(220), dp(46), (0.2, 0.5, 0.25, 1))
        self.button('phelp', 'Aide', W / 2, y + dp(165), dp(220), dp(42), (0.16, 0.24, 0.46, 1), dp(14))
        self.button('plog', 'Journal d\'erreurs', W / 2, y + dp(110), dp(220), dp(42), (0.16, 0.24, 0.46, 1), dp(14))
        self.button('quit', 'Quitter la partie', W / 2, y + dp(55), dp(220), dp(42), (0.5, 0.18, 0.15, 1), dp(14))

    def draw_end(self, W, H):
        g = self.g
        win = g.winner == self.me
        x, y = self.panel(W, H, dp(340), dp(270))
        text('Victoire !' if win else 'Défaite', W / 2, y + dp(228), dp(30),
             (0.5, 1, 0.5, 1) if win else (1, 0.5, 0.45, 1))
        m, s = divmod(int(g.time), 60)
        text('Durée : %d min %02d s' % (m, s), W / 2, y + dp(188), dp(14), (0.9, 0.95, 1, 1), bold=False)
        text('Ennemis vaincus : %d  -  Héros niveau %d' % (g.kills[self.me], g.heroes[self.me].level), W / 2, y + dp(166), dp(14),
             (0.9, 0.95, 1, 1), bold=False)
        if not self.net:
            self.button('again', 'Rejouer', W / 2, y + dp(112), dp(220), dp(46), (0.2, 0.5, 0.25, 1))
        self.button('emenu', 'Menu', W / 2, y + dp(55), dp(220), dp(42), (0.16, 0.24, 0.46, 1), dp(14))

    def draw_help(self, W, H):
        Color(0.04, 0.06, 0.10, 1)
        Rectangle(pos=(0, 0), size=(W, H))
        page = self.help_page
        nfp = 3 + len(C.FACTION_ORDER)
        titles = ['commandes', 'progression du héros', 'objets, boutique et camps neutres'] + [
            'sorts : ' + C.FACTIONS[f]['name'] for f in C.FACTION_ORDER]
        text('Aide - %s (%d/%d)' % (titles[page], page + 1, nfp), W / 2, H - dp(26), dp(20), (1, 0.92, 0.55, 1))
        pages = (
            ['Pouce gauche : déplace le héros dans toutes les directions (monter et descendre permet de contourner ou de viser).',
             'Bouton rouge ATTAQUE : le héros frappe. À l\'arrêt, il frappe tout seul ; maintenez le bouton pour frapper en marchant.',
             'Triangle rouge au-dessus d\'un ennemi : c\'est la cible que votre héros frappe (cercle rouge au sol = à portée). '
             'Les chiffres affichés sont les dégâts de ses coups.',
             'Cartes en haut : produire une unité (appui long = 5). Le chiffre est le coût en or.',
             'Boutons du bas : ordre donné à toute l\'armée. Tenir : reste près de la base. Avancer : attaque. '
             'Retraite : revient à la base. Suivre : reste autour du héros (corps à corps devant, tireurs et catapultes derrière).',
             'Le héros traverse les unités ennemies (ralenti au contact) : il ne peut pas être enfermé. Seule une base ennemie est solide.'],
            ['Le héros gagne de l\'expérience quand des ennemis meurent près de lui (barre bleue sous sa vie). '
             'Niveau maximum : 10. À chaque niveau : +1 point de compétence, plus de vie et de dégâts.',
             'Au début, aucun sort n\'est appris : touchez le + doré d\'un sort pour dépenser un point. '
             'Les petits points sous chaque sort indiquent son niveau.',
             'Un sort passe au niveau 2 avec le niveau de héros 3, et au niveau 3 avec le niveau 5. '
             'Le sort ultime (cercle isolé en haut à gauche des sorts) se débloque au niveau de héros 6.',
             'Le chiffre sur un sort est le nombre de secondes avant de pouvoir le relancer.'],
            ['OBJETS ET BOUTIQUE',
             'Près de votre base, le bouton Boutique apparaît : achetez avec votre or. Le héros porte 3 objets (en haut de l\'écran). '
             'Un objet à bord vert est un consommable : touchez-le pour l\'utiliser. Un objet à bord doré est un bonus permanent.',
             'Potion de soin : 40 % de vie. Cor de guerre : armée proche +25 % de dégâts pendant 10 s. Bottes de vitesse : +15 % de vitesse. '
             'Anneau de force : +20 % de dégâts. Amulette de vie : +25 % de vie.',
             'CAMPS NEUTRES',
             'Des créatures gardent trois camps sur le bord haut du terrain (montez avec la manette). Elles se réveillent quand '
             'votre héros approche, puis attaquent aussi vos unités : amenez votre armée (attitude Suivre) pour les vaincre plus vite. '
             'Les vaincre rapporte de l\'or, de l\'expérience et un objet. Elles reviennent 150 s plus tard.',
             'Le camp du centre est le plus dangereux et le plus rentable. Le héros adverse explore aussi les camps de son côté '
             'pendant que son armée se regroupe.'],
            [])
        if page < 3:
            y = H - dp(58)
            for ln in pages[page]:
                head = ln.isupper()
                _, hh = text(ln, dp(60), y, dp(11.5) if head else dp(10.5), (1, 0.9, 0.45, 1) if head else (0.9, 0.95, 1, 1),
                             anchor='l', bold=head, wrap=W - dp(100), halign='left')
                y -= hh + dp(7 if head else 6)
        else:
            fac = C.FACTION_ORDER[page - 3]
            colw = (W - dp(110) - 2 * dp(10)) / 3
            for ci, hd in enumerate(C.HEROES[fac]):
                x0 = dp(54) + ci * (colw + dp(10))
                y = H - dp(60)
                text('%s - %s' % (hd['name'], hd['role']), x0, y, dp(12), (1, 0.9, 0.45, 1), anchor='l')
                yy = y - dp(28)
                for sp in list(hd['spells']) + [hd['ultimate']]:
                    ult = sp is hd['ultimate']
                    pic(sp['icon'], x0, yy - dp(15), dp(28), dp(28))
                    text(sp['name'] + (' (ultime)' if ult else ''), x0 + dp(34), yy + dp(2), dp(10.5), anchor='l')
                    text('%ds' % int(sp['cd']), x0 + colw - dp(4), yy + dp(2), dp(9), (0.7, 0.8, 0.95, 1), anchor='r',
                         bold=False)
                    _, hh = text(sp['desc'], x0 + dp(34), yy - dp(13), dp(8.5), (0.88, 0.92, 1, 1), anchor='l',
                                 bold=False, wrap=colw - dp(38), halign='left')
                    yy -= dp(13) + hh + dp(11)
        self.button('hback', 'Retour', W / 2 - dp(100), dp(34), dp(160), dp(38), (0.16, 0.24, 0.46, 1), dp(14))
        self.button('hnext', 'Suite >' if page < nfp - 1 else '< Début', W / 2 + dp(100), dp(34), dp(160), dp(38),
                    (0.14, 0.18, 0.32, 1), dp(14))

    def draw_log(self, W, H):
        Color(0.04, 0.06, 0.10, 1)
        Rectangle(pos=(0, 0), size=(W, H))
        text('Journal d\'erreurs', W / 2, H - dp(34), dp(20), (1, 0.92, 0.55, 1))
        text(self.dbg[:110], dp(60), H - dp(56), dp(9), (0.75, 0.85, 1, 0.9), anchor='l', bold=False)
        lines = list(ERRS)
        if not lines:
            lines = ['Aucune erreur enregistrée dans cette session.']
        s = '\n'.join(lines[-9:])
        text(s, dp(60), H - dp(80), dp(10), (0.9, 0.95, 1, 1), anchor='l', bold=False, wrap=W - dp(90),
             halign='left')
        self.button('lback', 'Retour', W / 2 - dp(100), dp(40), dp(160), dp(40), (0.16, 0.24, 0.46, 1), dp(14))
        self.button('lclear', 'Effacer', W / 2 + dp(100), dp(40), dp(160), dp(40), (0.5, 0.18, 0.15, 1), dp(14))

    # -------------------------------------------------------------- touchers (captes au niveau de la fenetre)
    def t_down(self, win, touch):
        return self.down(touch)

    def on_touch_down(self, touch):          # voie de secours : le widget racine recoit aussi les touchers
        return self.down(touch)

    def down(self, touch):
        try:
            if str(getattr(touch, 'button', 'left')).startswith('scroll'):
                return False
            x, y = touch.x, touch.y
            self.tpos[touch.uid] = (x, y)
            name = self.hit_at(x, y)
            self.dbg = 'toucher %d,%d -> %s (zones %d, écran %dx%d)' % (x, y, name, len(self.hit),
                                                                      Window.width, Window.height)
            if name is None:
                return False
            return self.press(name, touch.uid, x, y)
        except Exception:
            log_error('t_down')
            return False

    def press(self, name, uid, x, y):
        g = self.g
        snd = self.app.snd
        st = self.state
        if st == 'menu':
            if name == 'pvp':
                snd.play('sfx_click')
                self.state = 'pvp'
            elif name == 'newcamp':
                snd.play('sfx_click')
                self.state = 'newcamp'
            elif name == 'loadcamp':
                snd.play('sfx_click')
                self.state = 'loadcamp'
            elif name == 'snd':
                snd.toggle()
                snd.music('music_menu', 0.4)
            elif name == 'fxq':
                self.fx_full = not self.fx_full
            elif name == 'log':
                self.state = 'log'
                self.back_to = 'menu'
            elif name == 'help':
                self.state = 'help'
                self.help_page = 0
                self.back_to = 'menu'
            return True
        if st == 'help':
            if name == 'hback':
                self.state = self.back_to
            elif name == 'hnext':
                self.help_page = (self.help_page + 1) % (3 + len(C.FACTION_ORDER))
            return True
        if st == 'pvp':
            if name.startswith('d') and name[1:].isdigit():
                self.diff = int(name[1:])
                snd.play('sfx_click')
            elif name == 'vscpu':
                snd.play('sfx_click')
                self.mp_role = None
                self.state = 'select'
            elif name == 'vsplayer':
                snd.play('sfx_click')
                self.mp_msg = ''
                self.state = 'mp'
            elif name == 'pback':
                self.state = 'menu'
            return True
        if st == 'mp':
            if name in ('mphost', 'mpjoin'):
                snd.play('sfx_click')
                self.mp_role = 'host' if name == 'mphost' else 'guest'
                self.state = 'select'
            elif name == 'mpback':
                self.state = 'pvp'
            return True
        if st in ('mphost', 'mpjoin', 'mpconn'):
            if name == 'mpcancel':
                self.mp_close()
                self.state = 'mp'
            elif st == 'mpjoin':
                if name.startswith('mpj_'):
                    hosts = self.mp_finder.hosts() if self.mp_finder else []
                    i = int(name[4:])
                    if i < len(hosts):
                        snd.play('sfx_click')
                        self.mp_connect(hosts[i][0])
                elif name.startswith('k_'):
                    k = name[2:]
                    self.mp_ip = self.mp_ip[:-1] if k == 'del' else (self.mp_ip + k)[:15]
                elif name == 'mpgo':
                    parts = self.mp_ip.split('.')
                    if len(parts) == 4 and all(p.isdigit() and int(p) < 256 for p in parts):
                        snd.play('sfx_click')
                        self.mp_connect(self.mp_ip)
                    else:
                        self.mp_msg = 'Adresse incomplète : 4 nombres séparés par des points.'
            return True
        if st == 'mpend':
            if name == 'mpmenu':
                self.to_menu()
            return True
        if st == 'newcamp':
            if name.startswith('nd') and name[2:].isdigit():
                self.new_diff = int(name[2:])
                snd.play('sfx_click')
            elif name.startswith('sv_'):
                slot = int(name[3:])
                snd.play('sfx_click')
                if self.store.load(slot) is None:
                    self.new_campaign(slot)
                else:
                    self.confirm = dict(kind='overwrite', slot=slot, back='newcamp')
                    self.state = 'confirm'
            elif name == 'nback':
                self.state = 'menu'
            return True
        if st == 'loadcamp':
            if name.startswith('sv_'):
                if self.store.load(int(name[3:])):
                    snd.play('sfx_click')
                    self.enter_campaign(int(name[3:]))
            elif name.startswith('sd_'):
                self.confirm = dict(kind='delete', slot=int(name[3:]), back='loadcamp')
                self.state = 'confirm'
            elif name == 'lcback':
                self.state = 'menu'
            return True
        if st == 'confirm':
            c = self.confirm or {}
            if name == 'cfyes':
                if c.get('kind') == 'delete':
                    self.store.delete(c['slot'])
                    self.state = 'loadcamp'
                else:
                    self.new_campaign(c['slot'])
            elif name == 'cfno':
                self.state = c.get('back', 'menu')
            return True
        if st == 'campaign':
            if name == 'ccont' and self.camp:
                nxt = S.next_mission(self.camp)
                if nxt:
                    snd.play('sfx_click')
                    self.brief_id = nxt
                    self.state = 'brief'
            elif name == 'cback':
                self.state = 'menu'
            return True
        if st == 'brief':
            if name == 'bgo':
                snd.play('sfx_click')
                if K.first_of_act(self.brief_id):
                    self.card_t0 = self.t
                    self.state = 'actcard'
                else:
                    self.start_mission(self.brief_id)
            elif name == 'bback':
                self.state = 'campaign'
            return True
        if st == 'dialog':
            if name == 'dlg':
                words = len(self.dlg[min(self.dlg_i, len(self.dlg) - 1)][1].split(' '))
                if int((self.t - self.dlg_t0) * DLG_WORDS_PER_S) + 1 < words:
                    self.dlg_t0 = -1e9                      # premier appui : tout le texte s'affiche
                else:
                    self.dlg_i += 1
                    self.dlg_t0 = self.t
                    if self.dlg_i >= len(self.dlg):
                        self.dialog_done()
            elif name == 'dskip':
                self.dialog_done()
            return True
        if st == 'actcard':
            if name == 'card':
                snd.play('sfx_click')
                self.start_mission(self.brief_id)
            return True
        if st == 'actend':
            if name == 'card':
                snd.play('sfx_click')
                self.state = 'mend'
            return True
        if st == 'recap':
            if name == 'rcont':
                snd.play('sfx_click')
                self.state = 'campaign'
            return True
        if st == 'mend':
            if name == 'mnext':
                nxt = K.next_id(self.mission.mid)
                self.g = None
                self.brief_id = nxt
                self.state = 'brief'
            elif name == 'mretry':
                self.start_mission(self.mission.mid)
            elif name == 'mmenu':
                self.g = None
                self.state = 'campaign'
                self.app.snd.music('music_menu', 0.4)
            return True
        if st == 'select':
            if name.startswith('fac_'):
                self.sel_fac = name[4:]
            elif name.startswith('pick_'):
                self.sel_hero = int(name[5:])
                snd.play('sfx_click')
                if self.mp_role:
                    self.mp_picked()
                else:
                    self.start()
            elif name == 'sback':
                self.state = 'mp' if self.mp_role else 'pvp'
                if self.mp_role:
                    self.mp_role = None
            return True
        if st == 'log':
            if name == 'lback':
                self.state = self.back_to
            elif name == 'lclear':
                del ERRS[:]
                _ERR.clear()
                if self.app:
                    self.app.last_error = ''
            return True
        if st == 'pause':
            if name == 'resume':
                self.state = 'game'
            elif name == 'plog':
                self.state = 'log'
                self.back_to = 'pause'
            elif name == 'phelp':
                self.state = 'help'
                self.help_page = 0
                self.back_to = 'pause'
            elif name == 'quit':
                self.to_menu()
            return True
        if st == 'end':
            if name == 'again':
                self.start()
            elif name == 'emenu':
                self.to_menu()
            return True
        if st == 'shop':
            if name.startswith('buy_'):
                self.act('b', name[4:])
            elif name == 'sclose':
                self.state = 'game'
            return True
        # en partie
        if name == 'shop':
            self.state = 'shop'
            self.roles, self.stick, self.move, self.atk = {}, None, 0.0, False
        elif name.startswith('slot_'):
            self.act('u', int(name[5:]))
            snd.play('sfx_click', 0.5)
        elif name == 'pause':
            self.state = 'pause'
            self.roles, self.stick, self.move, self.atk = {}, None, 0.0, False
        elif name.startswith('card_'):
            kind = name[5:]
            if self.act('q', kind):
                snd.play('sfx_click', 0.5)
            self.hold = (uid, kind, self.t, False)
            self.roles[uid] = 'card'
        elif name.startswith('stance_'):
            self.act('s', name[7:])
            snd.play('sfx_click', 0.5)
        elif name.startswith('learn_'):
            self.act('l', int(name[6:]))
        elif name.startswith('spell_'):
            self.act('c', int(name[6:]))
        elif name == 'atk':
            self.atk = True
            self.roles[uid] = 'atk'
        elif name == 'stickzone' and self.stick is None:
            sl = dp(54)
            ox = max(sl + dp(50), min(sl + dp(250) - dp(50), x))
            self.stick = (uid, ox, y)
            self.roles[uid] = 'stick'
            self.move = 0.0
        return True

    def t_move(self, win, touch):
        return self.move_ev(touch)

    def on_touch_move(self, touch):
        return self.move_ev(touch)

    def move_ev(self, touch):
        try:
            if touch.uid in self.tpos:
                self.tpos[touch.uid] = (touch.x, touch.y)
            if self.roles.get(touch.uid) == 'stick' and self.stick:
                _, ox, oy = self.stick
                v = max(-1.0, min(1.0, (touch.x - ox) / dp(46)))
                if self.mirror:
                    v = -v                                  # terrain en miroir : droite de l'écran = vers la gauche du terrain
                w = max(-1.0, min(1.0, (touch.y - oy) / dp(46)))
                self.move = 0.0 if abs(v) < 0.18 else v
                self.my = 0.0 if abs(w) < 0.18 else w
                return True
        except Exception:
            log_error('t_move')
        return False

    def t_up(self, win, touch):
        return self.up_ev(touch)

    def on_touch_up(self, touch):
        return self.up_ev(touch)

    def up_ev(self, touch):
        try:
            self.tpos.pop(touch.uid, None)
            role = self.roles.pop(touch.uid, None)
            if role == 'stick':
                self.stick = None
                self.move = 0.0
                self.my = 0.0
            elif role == 'atk':
                self.atk = False
            elif role == 'card':
                self.hold = None
            return role is not None
        except Exception:
            log_error('t_up')
        return False

    def on_key(self, win, key, *a):
        try:
            if key == 27:
                if self.state == 'game':
                    self.state = 'pause'
                    self.roles, self.stick, self.move, self.atk = {}, None, 0.0, False
                    return True
                if self.state in ('pause', 'shop'):
                    self.state = 'game'
                    return True
                if self.state in ('log', 'help'):
                    self.state = self.back_to
                    return True
                if self.state == 'select':
                    self.state = 'mp' if self.mp_role else 'pvp'
                    self.mp_role = None
                    return True
                if self.state == 'mp':
                    self.state = 'pvp'
                    return True
                if self.state in ('mphost', 'mpjoin', 'mpconn'):
                    self.mp_close()
                    self.state = 'mp'
                    return True
                if self.state == 'mpend':
                    self.to_menu()
                    return True
                if self.state == 'actcard':
                    self.state = 'brief'
                    return True
                if self.state == 'actend':
                    self.state = 'mend'
                    return True
                if self.state == 'recap':
                    self.state = 'campaign'
                    return True
                if self.state in ('pvp', 'newcamp', 'loadcamp', 'campaign'):
                    self.state = 'menu'
                    return True
                if self.state == 'confirm':
                    self.state = (self.confirm or {}).get('back', 'menu')
                    return True
                if self.state == 'brief':
                    self.state = 'campaign'
                    return True
                if self.state == 'mend':
                    self.g = None
                    self.state = 'campaign'
                    return True
                if self.state == 'dialog':
                    return True
                if self.state == 'end':
                    self.to_menu()
                    return True
        except Exception:
            log_error('on_key')
        return False

    back_to = 'menu'
    help_page = 0
    sel_fac = 'kingdom'
    sel_hero = 0
    new_diff = 1
    me = 0                    # camp du joueur sur CE téléphone (0 = gauche ; 1 = droite pour l'invité en réseau)
    net = None                # session réseau (partie à 2 téléphones)
    mp_role = None            # 'host' ou 'guest' pendant la préparation d'une partie en réseau
    mp_msg = ''
    mp_ip = ''
    notice = ''
    mp_listener = mp_beacon = mp_finder = mp_conn = None
    mp_ips = None


class ChemRoisApp(App):
    title = 'Chemin des Rois'

    def build(self):
        global APP
        APP = self
        self.last_error = ''
        try:
            ExceptionManager.add_handler(_Handler())
        except Exception:
            pass
        self.snd = Snd(os.path.join(self.user_data_dir, 'snd'))
        try:
            Window.clearcolor = (0.04, 0.06, 0.10, 1)
        except Exception:
            pass
        self.view = GameView(self)
        return self.view

    def on_pause(self):
        return True


if __name__ == '__main__':
    ChemRoisApp().run()
