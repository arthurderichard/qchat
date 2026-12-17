# QChat

Messagerie instantanée **pair-à-pair** pour le réseau interne, sous Linux.
Aucun serveur : chaque poste discute directement avec les autres.

- **Chiffrement de bout en bout** de tous les échanges (et confidentialité persistante).
- **Notifications de bureau** natives (GNOME, KDE, XFCE, Cinnamon, MATE…). Un clic ouvre la conversation.
  Elles sont retirées dès que la conversation est lue (même après un redémarrage de QChat), et les
  simples informations ne restent pas dans la liste : pas de pastille sur l'icône du dock sans raison.
- **Compteur sur l'icône** : nombre de messages non lus (hors conversations en sourdine), via l'interface
  standard des docks (Ubuntu Dock, Dash to Panel, KDE Plasma, Latte, Plank, elementary…).
- **Groupes** : création, ajout de membres par n'importe quel membre, départ.
- **Partage d'images et de fichiers** (jusqu'à 200 Mo) dans les conversations et les groupes,
  chiffré lui aussi de bout en bout.
- **Interface moderne** aux couleurs de QChat, en **thème clair ou sombre** : suit par défaut le
  réglage du bureau (et ses changements en direct), ou se force via ☰ › Thème.
- **Réactions par emoji** sur les messages et les fichiers (❤️ 👍 👎 😂 😮 😢 🔥, ou n'importe quel emoji via +).
- **Mentions** dans les groupes : `@Tristan` met le message en évidence et prévient la personne.
- **Modification des messages** envoyés, avec l'historique des versions consultable par tous.
- **Réponse à un message** précis (citation cliquable) et **suppression** de ses propres messages.
- **Emoji** : sélecteur complet (bouton 😊 de la barre de message) avec recherche en français,
  raccourcis `:feu` au clavier et smileys `:)` convertis en 🙂.
- **Photos de profil et de groupe**, synchronisées chez tous vos contacts, et affichées à côté des
  messages de chacun dans les groupes.
- **GIF** : recherche et envoi de GIF depuis l'onglet *GIF* du bouton 😊, sans rien configurer (KLIPY).
- **Wizz** : `/wizz` (ou `/poke`), ou le menu *Interactions* de la conversation, fait surgir chez le destinataire une fenêtre animée et sonore. Un message peut aussi être envoyé en wizz ou en poke : il s'affiche dans cette fenêtre.
- **Jeux** : l'onglet 🎲 d'une conversation ou d'un groupe lance une partie (le **Perudo**, les dés menteurs, pour commencer). Les autres cliquent sur *Rejoindre* ; celui qui lance est l'hôte et arbitre la partie. Tout passe par des **salons invisibles** (rien dans l'historique) : l'hôte tire les dés et transmet à chacun sa seule main, l'enchère et les tours sont partagés. Table animée avec infos en grand, **bannière de résultat**, **effets sonores**, **avatars**, **tchat** pour se chambrer, bouton **cacher son jeu**, **pendule** anti-blocage (l'arbitre joue à la place d'un absent), et réglages de l'hôte (**dés par joueur**, mode *À mort* ou *Vies*).
- **Personnes identifiées par leurs IP**, avec **plusieurs IP par personne** (Wi-Fi, Ethernet…).
- **File d'attente hors ligne** : un message à quelqu'un d'absent part automatiquement à son retour.
- **Sourdine** d'une conversation pendant 1 h, 4 h ou 12 h, signalée aux autres participants.
- **Accusés de distribution et de lecture** : 🕓 en attente, ✓✓ distribué, ✓✓ bleu lu ; dans un groupe, détail de qui a lu.
- **Découverte du réseau** (🔍, Ctrl+D) : analyse une plage d'IP et liste les postes où QChat est
  lancé, avec le nom et l'empreinte de la personne ; un clic pour l'ajouter.
- **Annonces automatiques** : les collègues présents apparaissent aussi seuls dans « Sur le réseau ».

## Installation

### Avec apt (recommandé)

Pour Ubuntu 22.04 et plus récent, Debian 12 et plus récent, et leurs dérivées (Linux Mint, Pop!_OS…).
Le dépôt est signé : apt refuse tout paquet qui n'a pas été publié par le projet.

**1. Ajouter la clé de signature du dépôt**

```bash
sudo curl -fsSLo /usr/share/keyrings/qchat-archive-keyring.gpg https://arthurderichard.github.io/qchat/qchat-archive-keyring.gpg
```

Facultatif, pour vérifier la clé — l'empreinte affichée doit être
`58FB 7C5A 3A56 A870 274E  FF6B 26DE DB67 9AE3 DF57` :

```bash
gpg --show-keys /usr/share/keyrings/qchat-archive-keyring.gpg
```

**2. Ajouter le dépôt QChat aux sources d'apt**

```bash
echo "deb [signed-by=/usr/share/keyrings/qchat-archive-keyring.gpg] https://arthurderichard.github.io/qchat ./" | sudo tee /etc/apt/sources.list.d/qchat.list
```

**3. Installer**

```bash
sudo apt update
sudo apt install qchat
```

QChat apparaît dans le menu des applications et se lance automatiquement en arrière-plan à
l'ouverture de session suivante. Pour le démarrer tout de suite : `qchat`.

**Démarrage automatique** (depuis la 1.7.0) : QChat est un **service utilisateur systemd**,
`qchat.service`, activé pour tous les comptes du poste. Il démarre avec la session graphique, quel que
soit le bureau (GNOME, KDE Plasma, et tout environnement qui active `graphical-session.target`), et
systemd le relance s'il s'arrête anormalement. Pour les bureaux qui n'activent pas cette cible (XFCE,
MATE…), l'entrée XDG `/etc/xdg/autostart/fr.qchat.QChat.desktop` prend le relais ; les deux ne lancent
jamais QChat deux fois. Les comptes système, dont l'écran de connexion (`gdm`), sont exclus. Si le port
45455 est encore occupé au démarrage (session précédente en train de se fermer), le service attend
15 s puis laisse systemd réessayer, sans fenêtre d'erreur.

```bash
systemctl --user status qchat.service      # état de QChat pour la session en cours
journalctl --user -u qchat.service         # son journal
```

Pour qu'un utilisateur ne démarre plus QChat automatiquement : désactivez-le dans les « Applications
au démarrage » de son bureau (respecté par le service comme par l'entrée XDG), ou
`systemctl --user mask qchat.service`. Pour tout le poste : `sudo systemctl --global disable qchat.service`.

**Mises à jour automatiques** (depuis la 1.5.0) : le paquet installe un minuteur systemd,
`qchat-update.timer`, qui interroge le dépôt QChat deux fois par jour au plus : vers 10 h et 15 h
(± 30 min pour étaler les postes), une vérification manquée poste éteint étant rattrapée au démarrage.
Il ne consulte que ce dépôt signé et ne met à jour que le paquet `qchat` (avec ses éventuelles
nouvelles dépendances). Dès que la nouvelle version est installée, QChat se relance tout seul : sans
rien changer s'il tournait en arrière-plan, sur la même conversation si la fenêtre était ouverte. Il
attend pour cela qu'aucun message ne soit en cours de saisie ni aucune fenêtre secondaire ouverte.
Une notification annonce ensuite la nouvelle version.

**Nouveautés** : au premier affichage de QChat après une mise à jour, une fenêtre résume tout ce qui a
changé depuis votre version précédente, même si plusieurs versions se sont installées entre-temps.
☰ › *Nouveautés* la rouvre avec tout l'historique. Le détail est dans [CHANGELOG.md](CHANGELOG.md),
qui sert aussi de notes de version sur GitHub.

**Rechercher des mises à jour** (menu ☰) : vérifie tout de suite le dépôt. Si une version plus récente
existe, *Installer et redémarrer* l'installe (sans mot de passe : une règle polkit fournie par le
paquet autorise chaque utilisateur connecté à lancer `qchat-update.service`, et uniquement lui) puis
relance QChat. Si la nouvelle version est déjà installée, il propose simplement de redémarrer.

**Redémarrer** (menu ☰) relance l'application à la demande, par exemple juste après une mise à jour
faite à la main avec apt. Quand une version plus récente est installée, le bouton ☰ est mis en
évidence et l'entrée devient « Redémarrer pour passer en X.Y.Z ».

```bash
systemctl list-timers qchat-update.timer     # prochaine vérification
sudo systemctl start qchat-update.service    # vérifier tout de suite
journalctl -u qchat-update.service           # historique des mises à jour
sudo systemctl disable --now qchat-update.timer   # désactiver les mises à jour automatiques
```

Les postes encore en 1.4.0 ou avant doivent passer une fois à la main en 1.5.0
(`sudo apt update && sudo apt upgrade`) ; ensuite tout est automatique.

**Désinstallation** :

```bash
sudo apt remove qchat
sudo rm /etc/apt/sources.list.d/qchat.list /usr/share/keyrings/qchat-archive-keyring.gpg
```

Vos conversations restent dans `~/.local/share/qchat` ; supprimez ce dossier pour tout effacer.

**Sans ajouter le dépôt** : téléchargez `qchat_X.Y.Z_all.deb` depuis les
[Releases](https://github.com/arthurderichard/qchat/releases) puis
`sudo apt install ./qchat_X.Y.Z_all.deb` (pas de mises à jour automatiques dans ce cas).

**En cas de problème**
- `NO_PUBKEY` ou « n'est pas signé » : refaites l'étape 1 (clé absente ou incomplète).
- Deux entrées QChat dans le menu : une ancienne installation par `install.sh` est présente,
  retirez-la avec `./install.sh --uninstall` (ou `sudo ./install.sh --system --uninstall`).
- Les collègues ne vous voient pas : vérifiez le pare-feu (voir [Réseau](#réseau)).

### Depuis les sources

Dépendances (Ubuntu/Debian) : `sudo apt install python3-gi gir1.2-gtk-3.0 python3-nacl`

```bash
./install.sh                 # pour l'utilisateur courant
sudo ./install.sh --system   # pour tous les utilisateurs du poste (/opt/qchat)
./install.sh --uninstall     # désinstallation
```

L'installation ajoute QChat au menu des applications et le **lance en arrière-plan à l'ouverture de
session** : les notifications arrivent même fenêtre fermée. Fermer la fenêtre ne quitte pas
l'application ; utilisez ☰ › Quitter (Ctrl+Q).

Sans installation : `python3 -m qchat` depuis ce dossier.

### Réseau

| Port      | Usage                                        |
|-----------|----------------------------------------------|
| 45455/tcp | messages (chiffrés)                          |
| 45454/udp | annonces de présence (diffusion + unicast)   |

Si le pare-feu `ufw` est actif (`sudo ufw status`), ouvrez ces ports (`sudo ./install.sh --system` le fait automatiquement) :
`sudo ufw allow 45455/tcp && sudo ufw allow 45454/udp`.

## Utilisation

1. Au premier lancement, choisissez votre nom affiché.
2. **Ajouter quelqu'un**, au choix :
   - **🔍 Découverte** : la plage de votre sous-réseau est préremplie (modifiable : `10.102.0.0/23`,
     `10.102.4.1-50`, une IP… ; 4096 adresses max). Chaque poste QChat trouvé s'affiche avec son nom,
     ses IP et son empreinte → **Ajouter**. Une personne trouvée sur plusieurs IP n'apparaît qu'une
     fois. La sonde s'arrête avant la fin de la poignée de main : rien n'est créé ni notifié chez la
     personne sondée, mais son identité est authentifiée (réponse signée par sa clé).
   - bouton **+** › *Ajouter un contact par IP…*, en saisissant son nom et une ou plusieurs IP ;
   - un clic sur un collègue de la section **Sur le réseau**.
3. Dès la première connexion, QChat récupère sa clé et **associe automatiquement toutes ses autres
   IP**. Les IP restent modifiables dans la fiche du contact (bouton ⋮).
4. **Groupe** : **+** › *Nouveau groupe…* ; puis ⋮ › *Ajouter des membres…*. Les nouveaux membres
   reçoivent la liste complète des participants et peuvent écrire à tous, même sans les avoir ajoutés
   eux-mêmes.

Entrée envoie, Maj+Entrée fait un retour à la ligne.

**Options d'un message** : au survol d'un message apparaissent 😊 (réagir), ↩ (répondre) et, tout au
bout, **…** : *Répondre*, *Copier le texte*, *Modifier*, *Historique des modifications*, *Enregistrer
sous…* / *Afficher dans le dossier* (fichiers), *Informations* et *Supprimer*, selon le message. Un clic
droit sur le message ouvre le même menu.

**Réactions** : survolez un message et cliquez sur 😊, puis choisissez
un emoji. L'emoji surgit sur le message (zoom, légère rotation, rebond) puis se pose sur sa pastille,
qui chevauche le bas de la bulle. Cliquez sur une pastille pour ajouter ou retirer la vôtre ;
survolez-la pour voir l'emoji en grand et qui a réagi. Vous êtes notifié quand quelqu'un réagit à vos
messages.

**Modifier un message** : **…** › *Modifier* sur l'un de vos messages (ou clic droit › *Modifier*,
ou flèche ↑ dans une zone de saisie vide pour le dernier envoyé). Entrée enregistre, Échap annule.
Le message porte alors la mention « modifié » : cliquez dessus pour voir toutes ses versions.
Les postes en version antérieure à 1.2.0 continuent d'afficher le texte d'origine.

**Photos** : menu ☰ › *Mon identité* › **Choisir une photo…** (ou *Retirer*). L'image est recadrée en
carré et réduite, puis envoyée à tous vos contacts, même hors ligne (elle partira dès qu'ils seront
joignables). Pour un groupe : bouton ⋮ de la discussion › **Choisir une photo…** ; n'importe quel
membre peut la changer, et les nouveaux membres la reçoivent avec leur invitation. Les postes en
version antérieure à 1.3.0 continuent d'afficher les initiales.

**GIF** : onglet **GIF** du bouton 😊 de la barre de message (depuis la 1.14.0 ; bouton **GIF** séparé
avant), prêt à l'emploi (aucune clé à saisir). Les tendances
s'affichent, tapez pour chercher, survolez une vignette pour l'animer, cliquez (ou Entrée pour le premier
résultat) pour l'ajouter : le GIF est téléchargé puis placé dans le message en cours, comme une image
ordinaire (Entrée l'envoie, chiffré) — vos
contacts n'ont besoin ni d'Internet ni de rien d'autre. La recherche passe par le service KLIPY
(api.klipy.com), avec le filtrage de contenu le plus strict ; c'est la seule fonction de QChat qui
contacte Internet.

**Répondre à un message** : survolez-le et cliquez sur ↩ (ou clic droit › *Répondre*). Le message cité
apparaît au-dessus de la réponse ; cliquez sur la citation pour retrouver l'original. Échap annule.

**Supprimer un message** : clic droit sur l'un de vos messages › *Supprimer*. Chez vous comme chez vos
destinataires, il est remplacé par « Message supprimé par son auteur » ; son texte, ses versions, ses
réactions et sa pièce jointe sont effacés.

**Sourdine** : le bouton 🔔 en haut de la conversation (personne ou groupe) coupe ses notifications
pendant 1 h, 4 h ou 12 h, wizz compris ; *Réactiver les notifications* y met fin plus tôt. La
conversation porte alors 🔕 dans la liste. Les autres participants en sont informés : en conversation
directe, l'en-tête indique « 🔕 a mis la conversation en sourdine jusqu'à 15:30 », et chaque message
qui vous parvient pendant la sourdine porte 🔕 à côté de ses coches chez l'expéditeur (détail au survol
et dans *Informations*, membre par membre dans un groupe).

**Distribué, lu** : sous chacun de vos messages, 🕓 en attente (destinataire injoignable), ✓✓ gris
distribué sur son poste, ✓✓ bleu lu (la conversation a été affichée). Dans un groupe, « ✓ 1/3 » ou
« ✓✓ 2/3 » indique combien l'ont reçu ou lu ; survolez pour les noms, cliquez (ou clic droit ›
*Informations*) pour le détail de chaque membre avec l'heure. Seul l'auteur d'un message sait qui l'a
lu : les autres membres du groupe ne le voient pas. Les messages envoyés avant la 1.7.0, et ceux
envoyés à un poste plus ancien, n'indiquent que la distribution.

**Mentionner quelqu'un** (groupes) : tapez `@` puis le début de son nom ; choisissez dans la liste
(↑/↓ puis Entrée ou Tab). `@Prénom` suffit aussi quand le prénom est unique dans le groupe. La
mention apparaît en couleur, et la personne mentionnée voit le message marqué d'un trait et reçoit
une notification « … vous a mentionné ».

**Réagir** : survolez un message et cliquez sur 😊 : ❤️ 👍 👎 😂 😮 😢 🔥, ou **+** pour
choisir n'importe quel emoji. Un message composé uniquement d'emoji s'affiche en grand.

**Emoji** : le bouton 😊 ouvre un menu à deux onglets, *Emojis* et *GIF* (rouvert sur le dernier
utilisé). L'onglet *Emojis* liste tous les emoji, par catégorie, avec les
emoji récents en tête. Tapez pour chercher en français (« cœur », « pouce », « fête »…), Entrée insère
le premier résultat.

**Emojis personnalisés** (depuis la 1.12.0) : en fin de liste du sélecteur (onglet **Mes emojis**, à droite des catégories), **+** pour
en créer un à partir d'une image (réduite à 128 px), puis donnez-lui un nom. Un GIF animé reste animé
(depuis la 1.13.1) : au-delà de 48 Ko, QChat le réduit en taille puis en nombre d'images. Envoyé seul,
il s'anime en continu ; en réaction ou dans le sélecteur, il reste fixe et ne s'anime qu'au survol du
message, de la réaction ou de la case. Depuis la zone de saisie, un clic le place dans le message en
cours, au curseur (depuis la 1.15.1) : envoyé seul, il part en grand comme avant ; avec du texte ou
d'autres pièces jointes, il s'affiche au fil du texte, à la taille des lettres (en wizz ou en poke
aussi, animé dans la fenêtre du destinataire) ; seul ou avec d'autres emojis sans texte, en grand. Depuis
le 😊 d'un message, il sert de réaction. L'image voyage avec la réaction ou le message (vérifiée par son
empreinte SHA-256), les versions antérieures affichent `:nom:`. Clic droit : *Renommer…* ou *Retirer*.
Un emoji reçu s'ajoute aux vôtres avec le bouton *Ajouter à mes emojis* de l'aperçu qui s'affiche au
survol de sa réaction, par clic droit sur la réaction, ou **…** › *Ajouter à mes emojis* sur un sticker.

**Mise en forme et liens** (depuis la 1.14.0) : la barre au-dessus de la zone de saisie (affichée ou
masquée par le bouton **Aa**) met en **gras**, *italique*, souligné, ~~barré~~ ou code le texte
sélectionné à la souris, et transforme la sélection en lien. Ses boutons s'allument selon le texte
sélectionné. Sans sélection, ils s'appliquent à ce que vous tapez ensuite. La zone de saisie affiche
le message déjà mis en forme. Raccourcis : **Ctrl+B**, **Ctrl+I**, **Ctrl+U**, **Ctrl+Maj+X**,
**Ctrl+E**, **Ctrl+K** (lien). Un clic sur un lien de la zone de saisie permet de le modifier ou de le
retirer. Les adresses (`https://…`, `www.…`) sont cliquables d'office. Taper les marques fonctionne
aussi : `*gras*`, `_italique_`, `__souligné__`, `~barré~`, `` `code` ``, ```` ```bloc``` ````,
`[texte](https://adresse)`. C'est sous cette forme que le message voyage : les versions antérieures
affichent les marques telles quelles.

**Emoji au clavier** (depuis la 1.10.0), sans ouvrir le sélecteur :

- **`:mot`** : dès deux lettres après un `:`, une liste propose les emoji correspondants (`:feu` → 🔥,
  `:pouce` → 👍, `:mdr` → 😂…), les plus courants et vos récents en premier. ↑/↓ pour choisir,
  Entrée ou Tab pour insérer, Échap pour fermer. `:feu:` (fermé par un `:`) insère directement le
  premier. Rien ne se déclenche au milieu d'un mot : `10:30` ou `https://` restent tels quels.
- **Smileys** : `:)` 🙂, `:D` 😄, `;)` 😉, `:(` 😢, `:'(` 😭, `:P` 😛, `:o` 😮, `:*` 😘, `:|` 😐,
  `:/` 😕, `xD` 😆, `B)` 😎, `^^` 😊, `>:(` 😠, `<3` ❤️, `</3` 💔, `(y)` 👍, `(n)` 👎 sont convertis à
  la frappe de l'espace (ou à l'envoi s'ils terminent le message), seulement s'ils sont isolés.
- **Retour arrière** juste après une conversion rétablit le texte tapé, qui est alors envoyé tel quel.
  ☰ › *Convertir les smileys :) en 🙂* coupe la conversion des smileys.

**Copier** : surlignez un passage d'un message puis Ctrl+C, ou clic droit › *Copier le texte* pour
le message entier. Les images s'affichent sans nom de fichier ; clic droit pour les enregistrer.

**Wizz** : tapez `/wizz` (ou son alias `/poke`) puis Entrée, ou passez par le bouton **⚡ Interactions**
en haut d'une conversation avec une personne. Chez le destinataire — dans un groupe, chez
tous les membres — une fenêtre surgit au milieu de l'écran principal : elle tremble, l'avatar rebondit,
« WIZZ ! » ondule en arc-en-ciel au son d'un bzzz. *Répondre* ouvre la conversation ; elle se ferme seule
après quelques secondes. Anti-spam : un wizz ou poke toutes les 30 s au plus, toutes conversations confondues (et pas plus d'une fenêtre par contact toutes les 30 s à la réception) ; un wizz reçu plus de 2 min
après son envoi (destinataire hors ligne) est simplement noté dans la conversation. Sous Wayland, c'est
le bureau qui place la fenêtre (en général au centre de l'écran actif).

**Message en interaction** (depuis la 1.15.0) : menu **⚡ Interactions** › *Écrire un message en wizz*
(ou *en poke*), ou tapez `/wizz` ou `/poke` suivi du message. Un bandeau au-dessus de la zone de saisie
le rappelle (« Plutôt en poke » change de type, ✕ ou Échap revient à un message ordinaire). Chez le
destinataire, le texte s'affiche dans la fenêtre animée du wizz ou du poke, sous le titre, au lieu d'une
simple notification ; dans la conversation, la bulle porte l'étiquette « ⚡ Wizz » ou « 👉 Poke ». Les
pièces jointes sont acceptées : la première image s'affiche en grand dans la fenêtre (un GIF y est
animé), sinon la carte du premier fichier, et « +N » signale les autres ; un clic sur l'image ouvre la
conversation. Une pièce jointe encore en route s'ajoute à la fenêtre dès son arrivée. Mêmes règles anti-spam que les wizz : s'il faut patienter, le message
reste dans la zone de saisie ; à la réception, au-delà d'une fenêtre par contact toutes les 30 s (ou en
retard), il arrive comme un message ordinaire, avec son étiquette. Les versions antérieures le
reçoivent comme un message ordinaire.

**Images et fichiers** : bouton 📎, glisser-déposer n'importe où dans la fenêtre, ou Ctrl+V (fichiers copiés
dans le gestionnaire de fichiers, ou capture d'écran). Comme dans Teams, rien ne part tout de suite
(depuis la 1.15.0) : l'image, le GIF ou la carte du fichier prend place dans la zone de saisie, à
l'emplacement du curseur. Écrivez autour, ajoutez-en d'autres (32 au plus), déplacez-les en les faisant
glisser à la souris (ou Ctrl+X puis Ctrl+V), retirez-les avec Retour arrière ou par clic droit, puis
Entrée envoie le tout en **un seul message**, dans l'ordre choisi. Les images s'affichent en miniature,
et les GIF y sont animés ; chaque pièce jointe propose *Ouvrir*, *Enregistrer sous…* et *Afficher dans
le dossier*. Un message avec pièces jointes ne se modifie pas (supprimez-le et renvoyez-le) ; le
supprimer retire aussi ses pièces jointes. Les versions antérieures à 1.15.0 reçoivent le texte et
chaque pièce jointe comme des messages séparés.

**Visionneuse** : un clic sur une miniature (ou *Ouvrir*) affiche les images, les PDF et les fichiers
texte dans QChat même. Zoom avec + / − / 0 (ajuster), Ctrl+molette ou double-clic sur une image ;
← → passent aux autres fichiers de la discussion ; Échap ferme. Les autres types de fichiers s'ouvrent
avec l'application par défaut. Les PDF utilisent `pdftoppm` (paquet `poppler-utils`), et la coloration
du code utilise GtkSourceView (`gir1.2-gtksource-4`) s'il est installé. Les fichiers reçus sont rangés dans
`~/.local/share/qchat/files/` (droits 600, jamais exécutables). Un fichier destiné à quelqu'un
d'absent part à son retour, comme un message.

## Sécurité

- Chaque poste génère une **clé d'identité Ed25519** (`~/.local/share/qchat/identity.key`, droits 600).
  La personne est la clé ; ses IP y sont rattachées.
- Chaque connexion TCP commence par une **poignée de main signée avec clés X25519 éphémères** :
  les clés de session (une par sens) sont dérivées du secret éphémère et de la transcription
  (BLAKE2b). Les messages sont chiffrés en **XSalsa20-Poly1305** avec un compteur comme nonce, ce qui
  bloque rejeu, réordonnancement et altération. Les clés éphémères sont jetées : un vol ultérieur
  de la clé d'identité ne permet pas de déchiffrer le trafic passé.
- **Confiance au premier contact (TOFU)** : la clé est mémorisée à la première connexion. Quand une
  autre clé se présente ensuite pour un contact (réinstallation de QChat, nouveau poste), elle est
  **acceptée d'office** si elle porte le même nom et répond depuis l'adresse du contact (ou, depuis
  une nouvelle adresse, si l'ancienne clé est muette depuis 12 h), et si l'ancienne clé ne répond plus
  ailleurs depuis 10 min. La conversation, les groupes et les messages en attente sont gardés ; un
  message dans la conversation, une notification et un bandeau signalent le changement avec la
  nouvelle empreinte. Sinon (autre nom, ancienne clé encore active : IP reprise par un autre poste,
  homonyme, second ordinateur), rien n'est envoyé à ce poste et l'adresse est oubliée pour ce
  contact. Comparez les **empreintes** (☰ › *Mon identité* et fiche du contact) de vive voix pour
  une vérification forte.
- **Fiches en double réunies** : si une conversation s'est retrouvée reliée au poste d'une autre
  personne (clé acceptée à la main avec une version antérieure à la 1.14.3) alors qu'une seconde
  fiche au même nom reçoit les messages de la vraie personne, QChat réunit d'office les deux,
  historique et groupes compris, sur le bon poste. C'est aussi le cas, sans attendre l'autre poste,
  quand plus rien n'a été reçu de la fiche depuis l'acceptation manuelle de sa clé. En dernier
  recours, la fiche du contact propose « Réunir avec l'autre fiche » quand deux fiches portent le
  même nom.
- Les annonces UDP sont signées : personne ne peut s'attribuer les IP de quelqu'un d'autre.
- Les fichiers transitent dans la même session chiffrée, par blocs de 192 Ko ; leur empreinte
  SHA-256 est vérifiée à l'arrivée et les noms de fichiers sont nettoyés (pas de `../`).
- Les messages de groupe sont chiffrés séparément pour chaque membre. Un message de groupe venant
  d'un non-membre est ignoré.

**Limites connues**
- L'historique local (`qchat.db`) n'est pas chiffré sur le disque (droits 600). Utilisez le chiffrement
  du disque du poste.
- IPv4 uniquement. Les membres ajoutés à un groupe par un tiers sont acceptés sur la foi de ce
  membre (confiance transitive).
- Une même personne sur deux **ordinateurs** différents apparaît comme deux contacts. Plusieurs
  **interfaces** sur un même poste, en revanche, sont bien gérées.

## Développement

```bash
python3 -m unittest discover -s tests -v       # tests (crypto, livraison, groupes, hors ligne…)
python3 -m qchat --home /tmp/profilB --port 46002 --debug   # 2e profil sur le même poste
```

| Fichier            | Rôle                                                        |
|--------------------|-------------------------------------------------------------|
| `qchat/crypto.py`  | identité, poignée de main, canal chiffré                    |
| `qchat/core.py`    | réseau : serveur TCP, envois, découverte UDP, groupes        |
| `qchat/store.py`   | base SQLite (contacts, IP, groupes, messages, file d'envoi) |
| `qchat/netutil.py` | interfaces réseau locales, validation des IP                |
| `qchat/notify.py`  | notifications D-Bus                                         |
| `qchat/launcher.py` | compteur de non-lus sur l'icône (LauncherEntry)            |
| `qchat/changelog.py` | lecture de CHANGELOG.md (fenêtre « Nouveautés »)           |
| `qchat/gui.py`     | interface GTK 3                                             |
| `qchat/gifs.py`    | recherche et téléchargement de GIF via l'API KLIPY           |
| `qchat/gifdecode.py` | décodeur GIF de secours quand gdk-pixbuf/glycin échoue      |
| `qchat/gifencode.py` | réduction d'un GIF animé à la taille d'un emoji personnalisé |
| `qchat/richtext.py` | mise en forme des messages (gras, italique…) et liens cliquables |
| `qchat/emojis.py`  | liste des emoji (noms et mots-clés français fournis par GTK)  |
| `qchat/session.py` | démarrage automatique (service systemd, entrée XDG)           |
| `qchat/updater.py` | détection d'une version installée plus récente et redémarrage |
| `qchat/viewer.py`  | visionneuse intégrée (images, GIF animés, PDF, texte)       |
| `qchat/thumbcache.py` | cache disque des aperçus d'images et des photos rondes   |
| `qchat/reactfx.py` | animations des réactions (apparition, envol, rebond au survol) |
| `qchat/wizz.py`    | fenêtre animée des wizz / poke et son bzzz                  |

## Publier une version

1. Mettre à jour `__version__` dans `qchat/__init__.py` et committer.
2. `git tag v1.2.3 && git push origin main v1.2.3`

GitHub Actions ([release.yml](.github/workflows/release.yml)) lance les tests, construit le `.deb`
(`packaging/build-deb.sh`), crée la Release GitHub et met à jour le dépôt apt signé sur la branche
`gh-pages` (`packaging/build-apt-repo.sh`), servi par GitHub Pages. Le secret `APT_GPG_PRIVATE_KEY`
contient la clé privée de signature du dépôt.

## Licence

[MIT](LICENSE)
