# Étude : un téléporteur pour humains

Étude menée sur 5 jours, une séance de travail par jour. Chaque séance reprend ce document, le critique et l'améliore sur un point précis.

| Jour | Date | Sujet | État |
|---|---|---|---|
| 0 | 28 nov. 2026 | Plan de départ (version 0) | ✅ fait |
| 1 | 29 nov. 2026 | Le bagage du cerveau : taille réelle des données | ✅ fait |
| 2 | 30 nov. 2026 | Comment lire un cerveau vivant | ⏳ prévu |
| 3 | 1er déc. 2026 | Comment écrire dans un nouveau cerveau et préparer le corps d'arrivée | ⏳ prévu |
| 4 | 2 déc. 2026 | La continuité de la conscience | ⏳ prévu |
| 5 | 3 déc. 2026 | Synthèse et plan final | ⏳ prévu |

---

## Version 0 : le plan de départ (28 nov. 2026)

### Idée centrale : ne pas envoyer les atomes

Envoyer la position de chaque atome du corps (environ 7 × 10²⁷ atomes) demanderait environ 10¹⁵ ans de transmission. C'est inutile : le corps remplace une grande partie de ses atomes au fil des années, et la personne reste la même. Ce qui fait qu'on est soi, c'est un plan de construction et l'état du cerveau.

### Couche 1 : le corps, envoyé comme une recette

- ADN : environ 1,5 Go.
- Un « patch » : cicatrices, morphologie exacte, état de santé.
- Le corps de destination est préparé à l'avance.

### Couche 2 : le cerveau, compressé

- Environ 10¹⁴ à 10¹⁵ synapses.
- Pour chacune : la cible (environ 37 bits, car il y a environ 86 milliards de neurones) et la force (quelques bits), soit environ 6 octets.
- Total estimé : 1 à 10 pétaoctets.
- À 1 Tbit/s : environ 2 h pour 1 Po, environ 22 h pour 10 Po.

> **Révisé au jour 1 :** fourchette de 0,5 Po à 45 Po selon ce qu'il faut vraiment copier, et seulement environ 50 To à envoyer le jour du voyage grâce au pré-envoi (voir le journal, jour 1).

### Couche 3 : la continuité

Transfert progressif : les deux cerveaux sont reliés en temps réel, la personne perçoit par les deux corps à la fois, le cerveau d'arrivée prend le relais zone par zone et celui de départ s'endort progressivement. Il n'y a jamais un original qui meurt pendant qu'une copie se réveille.

### Verrou restant

Lire et écrire l'état complet des synapses d'un cerveau vivant, sans l'abîmer, à l'échelle du nanomètre.

### Failles connues à traiter

1. La mémoire dépend peut-être de l'état chimique des molécules, pas seulement des connexions. Le bagage pourrait être beaucoup plus gros. *(Traité au jour 1 : le bagage reste transmissible sauf dans le scénario extrême « chaque molécule compte ».)*
2. On ne sait pas lire un cerveau vivant à cette résolution.
3. On ne sait pas écrire un état complet dans un cerveau.
4. Préparer un corps d'arrivée pose de lourdes questions éthiques.
5. Le transfert progressif suppose que la conscience peut s'étendre sur deux cerveaux à la fois. Ce n'est pas démontré.

---

## Journal des séances

*(Chaque séance ajoute ici sa section, avec ce qui a été revu, corrigé et amélioré.)*

### Jour 1 (29 nov. 2026) : le bagage du cerveau

**Objectif :** vérifier sévèrement l'estimation de la version 0 (1 à 10 Po) et chercher ce qu'elle oubliait.

#### 1. Les erreurs de la version 0

1. **L'adresse de chaque synapse était trop chère.** J'avais compté 37 bits pour dire vers quel neurone va une synapse, comme si chaque neurone pouvait se connecter à n'importe lequel des 86 milliards. En réalité, un neurone ne touche que des voisins à portée de ses branches, environ 100 000 à 1 000 000 de candidats. Pour un neurone qui a environ 7 000 synapses parmi 1 000 000 de voisins possibles, la théorie de l'information donne environ **9 bits par synapse** au lieu de 37 (environ 5 bits avec 100 000 voisins).
2. **La force d'une synapse est mieux connue que je ne l'avais dit.** Des mesures sur l'hippocampe distinguent environ 26 tailles de synapses différentes, soit environ **5 bits**.
3. **J'avais oublié tout ce qui n'est pas une synapse :**
   - l'**endroit exact** où la synapse touche le neurone, car un signal qui arrive au bout d'une branche ne compte pas autant qu'un signal près du centre ;
   - le **type de synapse** (excitatrice ou inhibitrice) et sa composition en récepteurs, qui fixent sa vitesse et sa façon de se renforcer ou de s'affaiblir ;
   - les **« étiquettes » de mémoire** : des marques chimiques qui décident si une synapse sera renforcée dans les heures suivantes ;
   - la **forme et les réglages de chaque neurone** (ses branches, la densité de ses canaux électriques) ;
   - les **cellules gliales** (environ 85 milliards, à peu près autant que de neurones). Elles règlent les synapses et la vitesse des signaux ;
   - l'**épigénétique** : dans chaque neurone, des marques sur l'ADN décident quels gènes sont actifs, ce qui change son comportement.

#### 2. Ce qu'on n'a PAS besoin d'envoyer : l'activité électrique

Il existe un argument fort. Lors de certaines opérations du cœur, on refroidit le patient au point que l'activité électrique du cerveau s'arrête complètement (électroencéphalogramme plat). Les patients se réveillent avec leurs souvenirs et leur personnalité. **L'activité électrique du moment ne fait donc pas partie de l'identité.** Seule la structure compte, ce qui retire une très grosse partie du problème. Il suffit d'envoyer un cerveau « à l'arrêt ».

#### 3. Le calcul refait : quatre scénarios

| Scénario | Ce qu'on copie | Taille | Temps à 1 Tbit/s | Temps à 100 Tbit/s |
|---|---|---|---|---|
| **Bas** | 150 000 milliards de synapses × 20 bits (adresse, force, position, type), plus environ 1 Ko par neurone et par cellule gliale | **environ 0,5 Po** | environ 1 h 15 | moins d'une minute |
| **Moyen** | 500 000 milliards de synapses × 52 bits (ajout des récepteurs, de la plasticité et des étiquettes), plus environ 20 Ko par neurone (forme, canaux, activité des gènes) et 2 Ko par cellule gliale | **environ 5 Po** | environ 11 h | environ 7 min |
| **Haut** | 1 million de milliards de synapses × 40 octets (composition détaillée en protéines), plus l'épigénome complet de chaque neurone (environ 4 Mo) et de chaque cellule gliale (environ 1 Mo) | **environ 470 Po** | environ 43 jours | environ 10 h |
| **Extrême** | Chaque protéine de chaque cellule, avec sa position (environ 1,7 × 10²¹ protéines × 100 bits) | **environ 21 Zo** (21 millions de Po) | environ 5 400 ans | environ 54 ans |

**Mon scénario de référence : le scénario moyen, environ 5 Po.** L'estimation de la version 0 (1 à 10 Po) tombe donc dans la bonne zone, mais pour de mauvaises raisons : j'avais surestimé l'adresse des synapses et oublié tout le reste, et les deux erreurs se compensaient.

Le scénario extrême me semble très peu probable. Les protéines d'une synapse se renouvellent en quelques jours ou semaines, alors que les souvenirs durent des dizaines d'années. La mémoire est donc gardée par la **structure** que ces protéines entretiennent, pas par chaque molécule.

#### 4. Les pistes de compression

1. **Adressage local** (déjà compté plus haut) : 9 bits au lieu de 37 par synapse.
2. **Envoyer la différence avec un cerveau type.** On dispose d'un atlas commun de tous les types de neurones. Pour chaque neurone, on n'envoie que son type et ce qui le distingue des autres neurones du même type, comme une vidéo qui n'envoie que ce qui change d'une image à l'autre. Pour l'épigénome, cela fait passer environ 4 Mo par neurone à environ 50 Ko. **Le scénario haut tombe d'environ 470 Po à environ 45 Po** (environ 4 jours à 1 Tbit/s, environ 1 h à 100 Tbit/s).
3. **Accepter une petite perte, comme une nuit de sommeil.** Le cerveau change déjà de lui-même : chaque jour, une petite partie des synapses apparaît, disparaît ou change de force, sans qu'on cesse d'être soi. Je propose une règle : **le téléporteur a le droit de faire une erreur plus petite que ce que le cerveau change seul en une nuit.** Cela permet d'arrondir les valeurs et de supprimer les détails qui ne changent rien.
4. **Nouvelle idée : le pré-envoi (sauvegarde incrémentale).** C'est le changement le plus important de la séance. Presque tout le cerveau change très lentement : la forme des neurones, l'épigénome, la plupart des synapses. On peut donc envoyer le gros du bagage **des jours ou des semaines à l'avance**, sans se presser, puis, le jour du voyage, n'envoyer que **ce qui a changé depuis**. Si environ 1 % des données change entre le pré-envoi et le départ, le bagage du jour tombe à **environ 50 To : environ 7 minutes à 1 Tbit/s, moins d'une seconde à 100 Tbit/s.** C'est le principe des sauvegardes d'ordinateur, appliqué au cerveau.

#### 5. Ce que la séance change dans le plan

- **Couche 2 révisée :** bagage de référence d'environ 5 Po (fourchette de 0,5 à 45 Po après compression), envoyé en grande partie à l'avance. Le jour du voyage, il ne reste qu'environ 50 To.
- **La transmission n'est plus un obstacle**, sauf dans le scénario extrême, que je juge très improbable.
- **Le verrou se déplace et devient plus précis.** Il ne suffit pas de lire les connexions : il faut aussi lire **la composition en récepteurs de chaque synapse** et **l'activité des gènes de chaque neurone**. C'est beaucoup plus difficile à mesurer que la simple carte des connexions. Ce sera le problème central du jour 2.
- **Nouvel avantage pour la couche 3 :** puisqu'un cerveau « à l'arrêt » garde l'identité, le transfert pourrait se faire pendant un sommeil profond ou une anesthésie. Le jour 4 devra comparer cette option au transfert conscient et progressif.

#### Questions ouvertes pour les jours suivants

- Jour 2 : peut-on lire les récepteurs d'une synapse et l'activité des gènes d'un neurone dans un cerveau vivant, ou seulement la carte des connexions ?
- Jour 2 : le pré-envoi suppose de pouvoir scanner le cerveau deux fois (une fois en entier, puis seulement les changements). Comment repérer ce qui a changé sans tout relire ?
- Jour 4 : transfert conscient et progressif, ou transfert pendant le sommeil ?
