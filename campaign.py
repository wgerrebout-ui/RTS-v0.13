"""Le Chemin des Rois - campagne « La Couronne fêlée » (Python pur, sans Kivy).

Quatre actes, un par peuple, trois missions chacun. Chaque mission enseigne une partie du jeu tout en racontant une
histoire commune : celle du prince Aurèle, qui prend la Couronne fêlée pour sauver son royaume de la Blême, et de ceux
que sa chute entraîne : les morts qui se souviennent (Morwen), la Horde chassée de ses terres (Gorak) et les Elfes de la
nuit gardiens du secret (Ysalen), contraints de s'unir contre lui.
"""
import corridor as C

# --------------------------------------------------------------------------- personnages
SPEAKERS = {
    'Chroniqueur': 'i_book',
    'Aurèle': 'em_kingdom',
    'Gorak': 'em_horde',
    'Ysalen': 'em_nightelf',
    'Morwen': 'em_undead',
    'La Couronne': 'i_star',
    'Conseil': 'i_star',
}

CHAPTERS = [
    dict(id=1, title='La Couronne fêlée', era='Acte I - Le Royaume', fac='kingdom',
         blurb="Le prince Aurèle combat la Blême qui ronge les Marches. Pour la vaincre, il ira trop loin.",
         teach='Déplacer, frapper, produire, donner des ordres'),
    dict(id=2, title='Ceux qui restent', era='Acte II - Les Morts-vivants', fac='undead',
         blurb="Relevée par la Couronne, la guérisseuse Morwen refuse d'obéir : elle se souvient de tout.",
         teach='Sorts, niveaux, sort ultime'),
    dict(id=3, title="L'exil de Gorak", era='Acte III - La Horde', fac='horde',
         blurb="Chassée de ses plaines, la Horde traverse les terres sauvages. Gorak doit choisir : vengeance ou alliance.",
         teach='Profondeur, camps neutres, objets, boutique'),
    dict(id=4, title='La veille', era='Acte IV - Les Elfes de la nuit', fac='nightelf',
         blurb="Les Elfes de la nuit gardent un secret. Il faut réunir ceux qui se haïssent avant qu'il ne soit trop tard.",
         teach="Défense, composition de l'armée, alliés"),
]

# --------------------------------------------------------------------------- missions
# Objectifs ('k') : move, kills, produce (kind), cast, learn, spells, ultlearn, level, ult, depth, camps, buy (key), use, stance, survive, base
# Actions ('do') : ('wave', equipe, [types]) ; ('every', periode_s, equipe, [types]) ; ('ai_on',) ; ('stance1', nom) ; ('gold', n)
# Champ 'year' : lieu affiché à côté du numéro de mission.


def G(k, text, n=1, **kw):
    d = dict(k=k, text=text, n=n)
    d.update(kw)
    return d


MISSIONS = [
    # ------------------------------------------------------------------ Acte I : le Royaume (la chute d'Aurèle)
    dict(id='1.1', chapter=1, title='La Blême', year='Les Marches du Nord', fac='kingdom', hero=0, enemy='undead', diff=0, ehero=0,
         gold=100, camps=False, ai_on=False, teach="Déplacer le héros et attaquer",
         intro=[("Chroniqueur", "On raconte qu'une couronne dort au bout du Chemin des Rois, dans le tombeau des premiers souverains. On raconte aussi qu'elle s'est fendue, et que de sa fêlure suinte la Blême : une pâleur qui ronge les champs et relève les morts."),
                ("Aurèle", "Je suis Aurèle, fils du roi Eldric. Mon père hésite, le conseil discute. Moi, je pars. Un prince qui reste assis n'est qu'un homme avec un titre.")],
         steps=[
             dict(say=[("Conseil", "Posez le pouce sur la zone en bas à gauche et glissez-le : votre héros avance.")],
                  goals=[G('move', 'Déplacez votre héros de 400 pas', 400)],
                  after=[("Aurèle", "Bien. Chaque lieue gagnée est un village qui vivra.")]),
             dict(say=[("Aurèle", "Des Blêmes ! Il y a trois jours, c'étaient des paysans."),
                       ("Conseil", "Approchez-vous d'un ennemi : votre héros frappe tout seul à l'arrêt. Le bouton rouge ATTAQUE le fait frapper en marchant.")],
                  do=[('wave', 1, ['soldier'] * 3)],
                  goals=[G('kills', 'Battez 3 ennemis', 3)],
                  after=[("Aurèle", "Elles reculent. Mais d'où viennent-elles ?")]),
         ],
         outro=[("Chroniqueur", "Premier sang. Aurèle jura de ne laisser aucun village à la Blême. Il ne mesurait pas encore le prix de ce serment.")]),

    dict(id='1.2', chapter=1, title='Le prix des villages', year='La route de l\'Aube', fac='kingdom', hero=0, enemy='undead', diff=0, ehero=0,
         gold=330, camps=False, ai_on=False, teach="Produire des unités",
         intro=[("Chroniqueur", "Les villages tombent plus vite que le conseil ne vote. Aurèle lève sa propre armée avec l'or de ses terres.")],
         steps=[
             dict(say=[("Conseil", "Touchez les cartes en haut de l'écran pour produire des unités. Un appui long en produit 5 d'un coup. Le chiffre est leur coût en or.")],
                  goals=[G('produce', 'Produisez 6 unités', 6)],
                  after=[("Aurèle", "Des forgerons, des bergers, des gamins qui ont menti sur leur âge. Je les ramènerai tous.")]),
             dict(say=[("Aurèle", "La Blême arrive en masse. Serrez les rangs et suivez-moi.")],
                  do=[('wave', 1, ['soldier'] * 4 + ['archer'] * 2)],
                  goals=[G('kills', 'Repoussez la vague (6 ennemis)', 6)],
                  after=[("Conseil", "L'attitude « Suivre » garde vos troupes autour du héros : corps à corps devant, tireurs derrière.")]),
         ],
         outro=[("Chroniqueur", "Pour chaque Blême abattue, deux autres se relevaient. Quelque chose, loin au nord, les rappelait.")]),

    dict(id='1.3', chapter=1, title='Val-Clair', year='Val-Clair, la ville blême', fac='kingdom', hero=0, enemy='undead', diff=0, ehero=0,
         gold=330, camps=False, ai_on=False, ebase=3200, teach="Donner des ordres à l'armée (attitudes)",
         intro=[("Chroniqueur", "Val-Clair, la plus belle ville des Marches, a été touchée. Les habitants ont la fièvre blême : dans une nuit, ils se relèveront."),
                ("Ysalen", "Prince, la Couronne n'est pas une arme. N'y touchez pas, vous ne feriez que l'éveiller davantage."),
                ("Aurèle", "Les vivants de Val-Clair sont condamnés, Ysalen. Moi non. Tenons d'abord les remparts.")],
         steps=[
             dict(say=[("Conseil", "Les boutons du bas donnent un ordre à toute l'armée. Choisissez « Tenir » : elle reste près de la base pour la défendre.")],
                  goals=[G('stance', 'Donnez l\'ordre « Tenir »', stance='hold')],
                  after=[("Aurèle", "Tenons la ligne !")]),
             dict(say=[("Aurèle", "Ils arrivent ! Ce sont leurs voisins... leurs enfants.")],
                  do=[('wave', 1, ['soldier'] * 5 + ['archer'] * 3)],
                  goals=[G('kills', 'Défendez la base (8 ennemis)', 8)],
                  after=[("Aurèle", "Je ne peux pas les sauver. Je peux sauver ceux qui restent. Il faut brûler Val-Clair.")]),
             dict(say=[("Conseil", "« Avancer » lance toute l'armée à l'assaut. Détruisez Val-Clair (la base ennemie).")],
                  do=[('ai_on',)],
                  goals=[G('stance', 'Donnez l\'ordre « Avancer »', stance='advance'), G('base', 'Détruisez Val-Clair (la base ennemie)')],
                  after=[]),
         ],
         outro=[("Aurèle", "Val-Clair est en cendres. Plus personne ne souffrira de la fièvre."),
                ("Chroniqueur", "Personne n'avait demandé aux survivants ce qu'ils voulaient. Cette nuit-là, Aurèle prit la route du tombeau, seul."),
                ("La Couronne", "Tu as fait ce qu'il fallait, prince. Viens. Je peux faire bien plus."),
                ("Chroniqueur", "Il posa la Couronne sur son front. Elle était chaude. Alors, tous les morts du royaume ouvrirent les yeux.")]),

    # ------------------------------------------------------------------ Acte II : les Morts-vivants (Morwen)
    dict(id='2.1', chapter=2, title='Réveil', year='Le Chemin des Rois, la nuit', fac='undead', hero=0, enemy='kingdom', diff=0, ehero=0,
         gold=260, camps=False, ai_on=False, teach="Apprendre et lancer des sorts",
         intro=[("Chroniqueur", "Quand la Couronne se referma sur Aurèle, tous les morts des Marches se relevèrent. Presque tous."),
                ("La Couronne", "Debout. Marche. Obéis."),
                ("Morwen", "Non. Je m'appelle Morwen, j'étais guérisseuse à Val-Clair. Je suis morte en tenant la main d'un enfant, et je me souviens de tout. Ça ne devrait pas être possible.")],
         steps=[
             dict(say=[("Conseil", "Vous avez 1 point de compétence. Touchez le + doré sur un sort pour l'apprendre.")],
                  goals=[G('learn', 'Apprenez un sort', 1)],
                  after=[("Morwen", "Je ne soigne plus. Mais je sais encore faire mal.")]),
             dict(say=[("Conseil", "Touchez le cercle du sort pour le lancer. Le chiffre indique le temps avant de pouvoir le relancer.")],
                  goals=[G('cast', 'Lancez vos sorts 3 fois', 3)],
                  after=[("Morwen", "Les croisés d'Aurèle nous chassent comme des bêtes. Voyons s'ils savent encore avoir peur.")]),
             dict(say=[("Morwen", "Ils portent l'aube sur leurs boucliers et la Couronne dans la tête. Les voilà.")],
                  do=[('wave', 1, ['soldier'] * 4 + ['archer'] * 2)],
                  goals=[G('kills', 'Battez 6 ennemis avec vos sorts', 6)],
                  after=[("Morwen", "Ils saignent encore. Ce sont des vivants qu'on a trompés.")]),
         ],
         outro=[("Chroniqueur", "Morwen comprit deux choses : la Couronne ne contrôlait pas tout, et quelqu'un, quelque part, savait pourquoi.")]),

    dict(id='2.2', chapter=2, title='Ceux qui se souviennent', year='Le marais de Cendre', fac='undead', hero=0, enemy='kingdom', diff=0, ehero=0,
         gold=260, camps=False, ai_on=False, hero_level=2, xp=2.5, teach="Progresser de niveau",
         intro=[("Chroniqueur", "D'autres morts avaient gardé leur nom. Ils se regroupèrent autour de Morwen, dans le marais de Cendre : on les appela les Restants.")],
         steps=[
             dict(say=[("Morwen", "Chaque croisé qui tombe près de moi me rend un souvenir. Battons-nous, et souvenons-nous."),
                       ("Conseil", "La barre bleue sous la vie du héros est son expérience. À chaque niveau : 1 point de compétence.")],
                  do=[('every', 30, 1, ['soldier'] * 5 + ['archer'] * 3), ('wave', 1, ['soldier'] * 5 + ['archer'] * 3)],
                  goals=[G('level', 'Atteignez le niveau 4', 4)],
                  after=[("Morwen", "Je sens mon pouvoir revenir. Dépensons ces points !")]),
             dict(say=[("Conseil", "Un sort monte de niveau pour 1 point : niveau 2 dès le niveau de héros 3, niveau 3 dès le niveau 5.")],
                  goals=[G('spells', 'Ayez 3 niveaux de sorts en tout', 3)],
                  after=[("Morwen", "Une morte qui se souvient et qui progresse : la Couronne n'avait pas prévu ça.")]),
         ],
         outro=[("Chroniqueur", "Dans les souvenirs de Morwen revenait sans cesse une dame aux yeux d'argent, qui disait : « N'y touchez pas ». Elle vivait dans la forêt de la Veille.")]),

    dict(id='2.3', chapter=2, title="Fort-Aurore", year='Fort-Aurore', fac='undead', hero=0, enemy='kingdom', diff=0, ehero=0,
         gold=420, camps=False, ai_on=False, hero_level=4, xp=2.5, teach="Sort ultime et assaut final",
         intro=[("Chroniqueur", "Pour atteindre la forêt, il faut passer Fort-Aurore, le poste des croisés. Ou le prendre."),
                ("Morwen", "Les Restants me suivent, maintenant. Il nous faut un abri.")],
         steps=[
             dict(say=[("Morwen", "Gagnons en puissance avant l'assaut.")],
                  do=[('every', 28, 1, ['soldier'] * 5 + ['archer'] * 3), ('wave', 1, ['soldier'] * 5 + ['archer'] * 3)],
                  goals=[G('level', 'Atteignez le niveau 6', 6)],
                  after=[("Conseil", "Au niveau 6, le sort ultime se débloque : touchez son + doré, puis son cercle isolé.")]),
             dict(say=[],
                  goals=[G('ultlearn', 'Apprenez le sort ultime (cercle isolé)')],
                  after=[]),
             dict(say=[("Morwen", "Que la Couronne apprenne ce que valent des morts qui choisissent !")],
                  goals=[G('ult', 'Lancez votre sort ultime')],
                  after=[("Morwen", "À Fort-Aurore !")]),
             dict(say=[("Conseil", "Donnez l'ordre « Avancer » et détruisez Fort-Aurore (la base ennemie).")],
                  do=[('ai_on',), ('stance1', 'hold')],
                  goals=[G('base', 'Détruisez Fort-Aurore (la base ennemie)')],
                  after=[]),
         ],
         outro=[("Morwen", "Dans les cachots, des guerriers enchaînés. Ils n'ont pas voulu s'agenouiller devant la Couronne."),
                ("Gorak", "Des morts nous libèrent ? Le monde est à l'envers."),
                ("Morwen", "Il l'est depuis le jour où Aurèle a posé cette Couronne. Venez avec nous."),
                ("Chroniqueur", "Ainsi la Horde de Gorak rejoignit l'histoire. Elle n'y entra pas de son plein gré.")]),

    # ------------------------------------------------------------------ Acte III : la Horde (Gorak)
    dict(id='3.1', chapter=3, title="L'exil", year='Les terres sauvages', fac='horde', hero=0, enemy='kingdom', diff=0, ehero=0,
         gold=200, camps=True, ai_on=False, hero_level=2, teach="Se déplacer en profondeur et vaincre un camp",
         intro=[("Chroniqueur", "Les croisés ont brûlé les plaines de la Horde pour s'emparer de ses forges. Gorak mène son peuple vers le sud, à travers les terres sauvages."),
                ("Gorak", "Je n'ai pas demandé cette guerre. Mais je ne la fuirai pas : je la traverserai.")],
         steps=[
             dict(say=[("Conseil", "Poussez la manette vers le haut : le héros monte vers le bord haut du terrain.")],
                  goals=[G('depth', 'Montez jusqu\'au bord haut du terrain', 3.0)],
                  after=[("Gorak", "Les terres sauvages ont des replis. Même un exilé peut y trouver sa place.")]),
             dict(say=[("Conseil", "Le camp de loups près de votre base se réveille quand vous approchez. Votre héros les affronte ; frappez et lancez vos sorts.")],
                  goals=[G('camps', 'Vainquez un camp de créatures', 1)],
                  after=[("Gorak", "Ces bêtes ont plus d'honneur que les croisés. Et elles laissent du butin.")]),
         ],
         outro=[("Chroniqueur", "La Horde survécut à la première semaine d'exil. Pas à la deuxième sans vivres.")]),

    dict(id='3.2', chapter=3, title='Le prix du fer', year='Le gué de la Corne', fac='horde', hero=0, enemy='kingdom', diff=0, ehero=0,
         gold=320, camps=True, ai_on=False, hero_level=3, teach="Boutique et objets",
         intro=[("Chroniqueur", "Pas de vivres, pas de fer. Les marchands du gué vendent aux exilés, à prix d'or.")],
         steps=[
             dict(say=[("Conseil", "Près de votre base, le bouton Boutique apparaît. Achetez une Potion de soin (70 or).")],
                  goals=[G('buy', 'Achetez une Potion de soin', 1, key='potion')],
                  after=[("Gorak", "Une potion dans le sac, c'est une vie de plus pour le chef.")]),
             dict(say=[("Conseil", "Touchez l'objet à bord vert en haut de l'écran pour l'utiliser.")],
                  goals=[G('use', 'Utilisez votre potion', 1)],
                  after=[("Gorak", "Bien. Maintenant, il nous faut plus qu'une potion.")]),
             dict(say=[("Conseil", "Vainquez deux camps : ils rapportent des objets que vous gardez.")],
                  goals=[G('camps', 'Vainquez 2 camps', 2)],
                  after=[("Gorak", "Le butin des terres sauvages paiera nos forges.")]),
         ],
         outro=[("Chroniqueur", "Au gué, un messager attendait Gorak. Il portait un sceau d'argent : « Si tu veux ta revanche, viens à la forêt de la Veille. Ysalen. »")]),

    dict(id='3.3', chapter=3, title='Le poste de Cor-d\'Aube', year='Cor-d\'Aube', fac='horde', hero=0, enemy='kingdom', diff=0, ehero=0,
         gold=420, camps=True, ai_on=False, hero_level=4, teach="Combiner armée, camps et assaut",
         intro=[("Chroniqueur", "Avant la forêt, il faut ouvrir la route : un poste de croisés bloque le passage."),
                ("Gorak", "La vengeance d'abord. Une dernière fois.")],
         steps=[
             dict(say=[("Conseil", "Choisissez l'ordre « Suivre » : votre armée accompagne le héros et l'aide contre les créatures.")],
                  goals=[G('stance', 'Donnez l\'ordre « Suivre »', stance='follow')],
                  after=[]),
             dict(say=[("Gorak", "Un raid se prépare. Produisez des troupes, puis nettoyez deux camps : il faut des vivres pour la route.")],
                  goals=[G('produce', 'Produisez 5 unités', 5), G('camps', 'Vainquez 2 camps', 2)],
                  after=[("Gorak", "Assez de fuite. Écrasons-les !")]),
             dict(say=[("Conseil", "Détruisez le poste des croisés (la base ennemie).")],
                  do=[('ai_on',)],
                  goals=[G('base', 'Détruisez le poste des croisés')],
                  after=[]),
         ],
         outro=[("Gorak", "Le poste est tombé. Mon peuple réclame la tête d'Aurèle."),
                ("Chroniqueur", "Il aurait pu marcher sur Haut-Aube. Il se tourna vers la forêt. Pour la première fois, la Horde choisit d'écouter.")]),

    # ------------------------------------------------------------------ Acte IV : les Elfes de la nuit (Ysalen)
    dict(id='4.1', chapter=4, title='La veille', year='La forêt de la Veille', fac='nightelf', hero=2, enemy='kingdom', diff=0, ehero=0,
         gold=300, camps=False, ai_on=False, teach="Composer son armée et défendre",
         intro=[("Chroniqueur", "Depuis mille ans, les Elfes de la nuit veillent sur un secret : la Couronne n'est pas une arme mais une serrure. Ce qu'elle retient est pire que la Blême."),
                ("Ysalen", "Nous aurions dû l'enterrer plus profond. Aujourd'hui, Aurèle envoie ses croisés brûler notre forêt.")],
         steps=[
             dict(say=[("Conseil", "Les archers (tireurs) battent les fantassins. Produisez 3 archers.")],
                  goals=[G('produce', 'Produisez 3 archers', 3, kind='archer')],
                  after=[("Ysalen", "Les archers de la Veille ne manquent jamais leur cible. Ils arrivent.")]),
             dict(say=[("Conseil", "Gardez votre armée près de la base (« Tenir ») : la base tire aussi sur les ennemis.")],
                  do=[('wave', 1, ['soldier'] * 6), ('every', 45, 1, ['soldier'] * 5 + ['archer'] * 2), ('stance1', 'advance')],
                  goals=[G('survive', 'Tenez 100 secondes', 100)],
                  after=[("Ysalen", "La Veille a tenu. Mais seule, elle ne tiendra pas longtemps.")]),
         ],
         outro=[("Chroniqueur", "Ysalen lâcha ses oiseaux : un vers le marais de Cendre, un vers les terres sauvages. Il lui fallait deux ennemis du prince, et elle n'avait que des ennemis les uns des autres.")]),

    dict(id='4.2', chapter=4, title='Les trois serments', year='La clairière des Serments', fac='nightelf', hero=2, enemy='kingdom', diff=0, ehero=0,
         gold=450, camps=False, ai_on=False, teach="Objets de soutien et défense",
         intro=[("Chroniqueur", "Gorak et Morwen répondirent à l'appel. Ils arriveraient dans quelques minutes, si la clairière tenait jusque-là.")],
         steps=[
             dict(say=[("Conseil", "Près de votre base, ouvrez la Boutique et achetez un Cor de guerre (130 or).")],
                  goals=[G('buy', 'Achetez un Cor de guerre', 1, key='horn')],
                  after=[("Ysalen", "Gardons-le pour le moment critique.")]),
             dict(say=[("Ysalen", "Voici leur première vague !")],
                  do=[('wave', 1, ['soldier'] * 6 + ['archer'] * 3)],
                  goals=[G('kills', 'Battez 9 ennemis', 9)],
                  after=[("Conseil", "Quand l'armée se bat, touchez le Cor de guerre en haut : elle frappe plus fort et plus vite pendant 10 s.")]),
             dict(say=[],
                  do=[('every', 45, 1, ['soldier'] * 5 + ['archer'] * 3 + ['heavy'] * 1), ('wave', 1, ['soldier'] * 5 + ['archer'] * 3 + ['heavy'] * 1)],
                  goals=[G('use', 'Utilisez le Cor de guerre'), G('survive', 'Tenez 120 secondes', 120)],
                  after=[("Ysalen", "Les voilà, enfin.")]),
         ],
         outro=[("Gorak", "Je me battrai à tes côtés, elfe. Pas à tes ordres."),
                ("Ysalen", "Cela me suffit."),
                ("Morwen", "Ni vous ni moi n'avons besoin de nous aimer. Aurèle ne fera pas de prisonniers."),
                ("Chroniqueur", "Trois peuples qui ne se faisaient pas confiance. Un seul chemin : celui des Rois.")]),

    dict(id='4.3', chapter=4, title='Le Chemin des Rois', year='Le tombeau des Rois', fac='nightelf', hero=2, enemy='kingdom', diff=0, ehero=0,
         gold=450, camps=False, ai_on=False, hero_level=3, teach="Bataille finale avec des alliés",
         intro=[("Chroniqueur", "Au bout du Chemin des Rois, Aurèle attend, couronné, dans la salle où tout a commencé."),
                ("Ysalen", "La Couronne ne se brise que de l'intérieur du tombeau. Tenons la porte en attendant les autres.")],
         steps=[
             dict(say=[("Conseil", "Tenez la ligne en attendant les renforts.")],
                  do=[('wave', 1, ['soldier'] * 6 + ['archer'] * 3), ('every', 40, 1, ['soldier'] * 5 + ['archer'] * 3)],
                  goals=[G('survive', 'Tenez 70 secondes', 70)],
                  after=[]),
             dict(say=[("Gorak", "La Horde est là !"),
                       ("Morwen", "Les Restants aussi. Pour ceux que la Couronne a pris."),
                       ("Aurèle", "Vous venez en nombre. Moi, je n'ai plus besoin d'amis : j'ai une couronne.")],
                  do=[('allies', ['soldier'] * 5 + ['archer'] * 4 + ['knight'] * 2), ('ai_on',), ('stance1', 'advance')],
                  goals=[G('base', "Détruisez le tombeau (la base ennemie)")],
                  after=[]),
         ],
         outro=[("La Couronne", "Prince... pourquoi... je me fissure..."),
                ("Aurèle", "Je me souviens de Val-Clair. Dites aux Marches que j'ai cru bien faire."),
                ("Ysalen", "La serrure se referme. Il faudra un gardien. La Veille ne finira jamais."),
                ("Morwen", "Et moi je resterai avec ceux qui restent. Les morts n'oublient pas."),
                ("Gorak", "La Horde repart sans terre, mais libre. C'est déjà plus que ce qu'on nous offrait."),
                ("Chroniqueur", "Ainsi s'acheva la guerre de la Couronne : sans vainqueur, mais avec des survivants. Le Chemin des Rois reste ouvert, pour qui voudra un jour le reprendre. À vous de jouer.")]),
]

MISSION_BY_ID = {m['id']: m for m in MISSIONS}
ORDER = [m['id'] for m in MISSIONS]


def next_id(mid):
    i = ORDER.index(mid)
    return ORDER[i + 1] if i + 1 < len(ORDER) else None


# --------------------------------------------------------------------------- execution d'une mission
class Mission:
    def __init__(self, mid, diff=0):
        self.mid = mid
        self.diff = min(max(int(diff), 0), 2)       # 0 Facile, 1 Normal, 2 Difficile (choisie a la creation de la campagne)
        self.d = MISSION_BY_ID[mid]
        self.step = -1
        self.finished = False
        self.won = False
        self.lost = False
        self.base = {}
        self.t0 = 0.0
        self.repeat = None

    # -- partie
    def create_game(self):
        d = self.d
        gd = self.diff if d['chapter'] >= 2 else 0       # l'acte I reste l'apprentissage : toujours en Facile
        g = C.Game(d['fac'], d['enemy'], diff=gd, hero0=d['hero'], hero1=d.get('ehero', 0))
        g.side[0].gold = d.get('gold', 220)
        g.xp_mult = (d.get('xp', 1.0), g.xp_mult[1])
        lv = d.get('hero_level', 1)
        h = g.heroes[0]
        if lv > 1:
            h.level = lv
            h.xp = C.XP_TOTAL[lv - 1]
            h.points = lv
            g._recalc(h, heal=True)
            h.hp = h.maxhp
        if not d.get('camps', False):
            g.camps = []
            g.mobs = []
        g.ai_on = bool(d.get('ai_on', False))
        if not g.ai_on:
            g.side[1].stance = 'advance'
        if 'ebase' in d:
            g.bases[1].hp = g.bases[1].maxhp = float(d['ebase'])
        return g

    # -- suivi
    def _snapshot(self, g):
        T = g.track
        self.base = dict(dist=T['dist'][0], kills=g.kills[0], casts=T['casts'][0], learned=T['learned'][0], ult=T['ult'][0],
                         camps=T['camps'][0], pr=dict(T['produced'][0]), buy=len(T['bought_log']),
                         use=len(T['used_log']), stance=len(T['stance_log']))
        self.t0 = g.time

    def val(self, g, o):
        T, b, k = g.track, self.base, o['k']
        h = g.heroes[0]
        if k == 'move':
            return T['dist'][0] - b['dist']
        if k == 'kills':
            return g.kills[0] - b['kills']
        if k == 'produce':
            pr = T['produced'][0]
            if o.get('kind'):
                return pr.get(o['kind'], 0) - b['pr'].get(o['kind'], 0)
            return sum(pr.values()) - sum(b['pr'].values())
        if k == 'cast':
            return T['casts'][0] - b['casts']
        if k == 'learn':
            return T['learned'][0] - b['learned']
        if k == 'spells':
            return sum(sp['lv'] for sp in h.spells)
        if k == 'ultlearn':
            return 1 if h.spells[3]['lv'] >= 1 else 0
        if k == 'level':
            return h.level
        if k == 'ult':
            return T['ult'][0] - b['ult']
        if k == 'depth':
            return T['ymax'][0]
        if k == 'camps':
            return T['camps'][0] - b['camps']
        if k == 'buy':
            return sum(1 for t, key in T['bought_log'][b['buy']:] if t == 0 and (not o.get('key') or key == o['key']))
        if k == 'use':
            return sum(1 for t, key in T['used_log'][b['use']:] if t == 0)
        if k == 'stance':
            return 1 if any(t == 0 and s == o['stance'] for t, s in T['stance_log'][b['stance']:]) else 0
        if k == 'survive':
            return g.time - self.t0
        if k == 'base':
            return 1 if g.winner == 0 else 0
        return 0

    def done(self, g, o):
        return self.val(g, o) >= o['n']

    def goals(self):
        if 0 <= self.step < len(self.d['steps']):
            return self.d['steps'][self.step]['goals']
        return []

    def status(self, g):
        out = []
        for o in self.goals():
            v = self.val(g, o)
            txt = o['text']
            if o['n'] > 1 and o['k'] not in ('depth', 'level', 'spells'):
                txt += ' (%d/%d)' % (min(int(v), o['n']), o['n'])
            elif o['k'] in ('level', 'spells'):
                txt += ' (%d/%d)' % (min(int(v), o['n']), o['n'])
            out.append((txt, v >= o['n']))
        return out

    # -- scenario
    def _scale(self, kinds):
        """Renforce les vagues ennemies selon la difficulte, a partir de l'acte II (l'acte I reste l'apprentissage)."""
        extra = (0.0, 0.2, 0.4)[self.diff] if self.d['chapter'] >= 2 else 0.0
        n = int(round(len(kinds) * extra))
        return list(kinds) + [kinds[i % len(kinds)] for i in range(n)] if kinds else list(kinds)

    def _act(self, g, a):
        k = a[0]
        if k == 'wave':
            g.spawn_wave(a[1], self._scale(a[2]) if a[1] == 1 else a[2])
            g.side[a[1]].stance = 'advance'
        elif k == 'every':
            self.repeat = [a[1], g.time + a[1], a[2], self._scale(a[3]) if a[2] == 1 else a[3]]
        elif k == 'ai_on':
            g.ai_on = True
        elif k == 'stance1':
            g.side[1].stance = a[1]
        elif k == 'allies':
            g.spawn_wave(0, a[1])
        elif k == 'gold':
            g.side[0].gold += a[1]

    def _enter(self, g, idx):
        self.step = idx
        self.repeat = None
        self._snapshot(g)
        st = self.d['steps'][idx]
        g.bases[1].locked = not any(o['k'] == 'base' for o in st['goals'])
        for a in st.get('do', []):
            self._act(g, a)
        return list(st.get('say', []))

    def update(self, g, dt):
        """Fait avancer le scenario. Retourne la liste des dialogues (orateur, texte) a afficher maintenant."""
        if self.finished:
            return []
        lines = []
        if self.step < 0:
            lines += self.d.get('intro', [])
            lines += self._enter(g, 0)
            return lines
        if g.winner == 1:
            self.finished = True
            self.lost = True
            return []
        if self.repeat and g.time >= self.repeat[1]:
            g.spawn_wave(self.repeat[2], self.repeat[3])
            g.side[self.repeat[2]].stance = 'advance'
            self.repeat[1] += self.repeat[0]
        st = self.d['steps'][self.step]
        if all(self.done(g, o) for o in st['goals']):
            lines += st.get('after', [])
            if self.step + 1 < len(self.d['steps']):
                lines += self._enter(g, self.step + 1)
            else:
                self.finished = True
                self.won = True
                lines += self.d.get('outro', [])
        return lines


# --------------------------------------------------------------------------- mise en scène : cartes d'acte, résumés, couleurs
SPEAKER_COLORS = {
    'Chroniqueur': (1.0, 0.92, 0.70, 1), 'Aurèle': (0.62, 0.82, 1.0, 1), 'Gorak': (1.0, 0.66, 0.36, 1),
    'Ysalen': (0.86, 0.72, 1.0, 1), 'Morwen': (0.62, 1.0, 0.76, 1), 'La Couronne': (1.0, 0.50, 0.42, 1),
    'Conseil': (0.60, 0.95, 1.0, 1),
}

_CARDS = [
    dict(card="Il y a une couronne au bout du Chemin des Rois. Quelqu'un a fini par aller la chercher.",
         epilogue="Val-Clair n'est plus qu'un champ de cendres. Au fond du tombeau, une couronne fêlée repose sur le front du prince. "
                  "Dans tout le royaume, les morts ouvrent les yeux."),
    dict(card="Quand la Couronne s'est refermée, les morts ont ouvert les yeux. Une seule s'est souvenue.",
         epilogue="Fort-Aurore est tombé. Dans ses cachots, des guerriers de la Horde enchaînés regardent les morts qui les libèrent."),
    dict(card="On ne fuit pas la guerre. On la traverse.",
         epilogue="Le poste de Cor-d'Aube est tombé et la route de la forêt est ouverte. Pour la première fois, la Horde choisit d'écouter."),
    dict(card="Trois peuples qui se haïssent. Un seul chemin.",
         epilogue="La Couronne est brisée. Aurèle est mort, Morwen veille avec ceux qui restent, Gorak mène une Horde libre "
                  "et Ysalen garde la serrure. Le Chemin des Rois reste ouvert."),
]
for _ch, _extra in zip(CHAPTERS, _CARDS):
    _ch.update(_extra)

RECAPS = {
    '1.1': "Aurèle a repoussé les premières Blêmes, d'anciens paysans, et juré de protéger chaque village des Marches.",
    '1.2': "Son armée sauve un village, puis deux, mais les Blêmes se relèvent toujours : quelque chose les rappelle.",
    '1.3': "Aurèle a brûlé Val-Clair, puis posé la Couronne fêlée sur son front. Tous les morts des Marches se sont relevés.",
    '2.1': "Morwen, relevée mais consciente, a refusé d'obéir à la Couronne et repoussé les croisés d'Aurèle.",
    '2.2': "Les Restants, des morts qui se souviennent, se sont rassemblés autour de Morwen dans le marais de Cendre.",
    '2.3': "Fort-Aurore est pris. Morwen a libéré des guerriers de la Horde que la Couronne avait enchaînés.",
    '3.1': "La Horde de Gorak, chassée de ses plaines par les croisés, traverse les terres sauvages.",
    '3.2': "Au gué de la Corne, Gorak a reçu un message d'Ysalen : « Viens à la forêt de la Veille ».",
    '3.3': "Le poste de Cor-d'Aube est tombé : la route de la forêt est ouverte et Gorak a choisi d'écouter plutôt que de se venger.",
    '4.1': "Les Elfes de la nuit ont repoussé les croisés, mais seuls ils ne tiendront pas. Ysalen appelle la Horde et les Restants.",
    '4.2': "Gorak et Morwen sont arrivés : trois peuples qui se méfient les uns des autres, face à un seul ennemi.",
    '4.3': "La Couronne est brisée, Aurèle est mort, et les trois peuples ont survécu à la guerre.",
}


def first_of_act(mid):
    ch = MISSION_BY_ID[mid]['chapter']
    return next(m['id'] for m in MISSIONS if m['chapter'] == ch) == mid


def last_of_act(mid):
    ch = MISSION_BY_ID[mid]['chapter']
    return [m['id'] for m in MISSIONS if m['chapter'] == ch][-1] == mid


def recap_of(save):
    """Résumé « Précédemment » d'une sauvegarde : ce qui s'est passé à la fin de la dernière mission accomplie."""
    return RECAPS.get(save['done'][-1]) if save and save['done'] else None
