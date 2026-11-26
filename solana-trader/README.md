# SOL Trend Guardian — bot de trading SOL/USDC pour wallet Phantom

Un bot qui gère un portefeuille **SOL / USDC** sur Solana, avec ta clé Phantom, en passant par
l'agrégateur **Jupiter**. Le swap intégré de Phantom prend environ 0,85 % ; Jupiter en direct ne coûte que quelques points de base.

> ⚠️ **À lire avant tout.** Aucun bot n'est « impeccable » et aucun backtest ne garantit le futur.
> Celui-ci a été conçu pour **perdre beaucoup moins que SOL dans les krachs**, pas pour gagner à chaque fois.
> Il perd souvent un peu, gagne rarement mais gros, et gagne **moins** que SOL pendant les bull runs.
> N'y mets que de l'argent que tu acceptes de perdre.

## Ce que fait le bot

Une fois par jour, à la clôture de la bougie journalière (00:00 UTC) :

1. **Signal** : 6 règles de suivi de tendance sur SOL (3 croisements de moyennes mobiles et 3 cassures de canal de Donchian,
   sur des horizons de 8 à 128 jours). La part de SOL détenue est la proportion de règles « haussières ».
2. **Filtre BTC** : si le bitcoin est sous sa moyenne mobile 100 jours, tout passe en USDC.
3. **Gestion du risque** : exposition réduite quand la volatilité de SOL dépasse 90 %/an, stop suiveur
   d'urgence à 6 ATR, paliers de 25 %, rééquilibrage seulement si l'écart dépasse 10 %.
4. Il compare avec le contenu réel du wallet et fait le swap SOL↔USDC nécessaire via Jupiter.

Le bot achète et vend du SOL au comptant, sans levier ni vente à découvert : au pire, il est 100 % en USDC.

**Garde-fous** : mode papier par défaut ; mode réel uniquement avec `--live` **et** `TRADER_LIVE_CONFIRM` ;
fichier `STOP` = arrêt immédiat ; contrôle de cohérence du prix (Jupiter vs marché, 3 %) ; plafond d'impact prix
(0,5 %) et de slippage (0,5 %) ; plafond par swap ; réserve de SOL pour les frais ; disjoncteur si le capital
chute de 50 % depuis son plus haut. Le bot vérifie aussi que chaque transaction ne demande **que** sa propre
signature avant de signer. Chaque décision est notée dans `state/journal.csv`.

## Résultats (détail complet : [`reports/RESULTATS.md`](reports/RESULTATS.md))

Simulation avec 10 000 $, frais et slippage inclus (13 pb par ordre). Le design a été **figé et commité avant**
d'être testé sur les 6 derniers mois (le « coffre-fort », jamais utilisé pendant la conception).

| Période | Bot | Buy & hold SOL | Pire baisse bot | Pire baisse SOL |
|---|---|---|---|---|
| Août 2020 → nov. 2026 (tout) | **+2 506 %** | +2 165 % | -47 % | -96 % |
| Août 2022 → nov. 2026 (sans la bulle 2021) | **+144 %** | +74 % | -47 % | -76 % |
| Janv. 2024 → nov. 2026 | **-15 %** | -31 % | -47 % | -76 % |
| 12 derniers mois | **-6 %** | -49 % | -17 % | -58 % |
| Coffre-fort : mai → nov. 2026 (jamais vu) | **+3 %** | -17 % | -17 % | -44 % |

À retenir :
- **2022** : bot -2 %, SOL -94 %. C'est là que se fait toute la différence.
- **2021 / 2023** : bot +1 266 % / +175 %, SOL +11 171 % / +919 %. En bull run, le bot rate une grosse partie de la hausse.
- Seulement **~28 % de trades gagnants** : beaucoup de petites pertes et quelques très gros gains. C'est normal pour du suivi de tendance, mais psychologiquement dur.
- Robuste : les **mêmes règles** battent le buy & hold en Sharpe sur ETH (2018-2026) et BTC (2015-2026). Le résultat tient avec des frais ×3 et avec un jour de retard à l'exécution.
- Ré-optimiser les paramètres en continu **dégrade** les résultats. Le bot garde donc des paramètres fixes.
- Statistiquement : en tenant compte des ~250 configurations essayées pendant le développement, la probabilité que l'avantage soit réel et pas de la chance n'est que d'environ **50 %** (Sharpe « dégonflé », calcul prudent).
- **Le machine learning a été testé et rejeté** : gradient boosting sur une trentaine d’indicateurs, en horaire, 4h et journalier.
  Sa capacité à prédire (AUC 0,47 à 0,55) n'est pas meilleure que le hasard. Le code reste dans `trader/strategies/ml.py` pour la recherche.

## Installation

```bash
cd solana-trader
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest            # 40 tests
python -m trader fetch      # télécharge l'historique
python -m trader evaluate   # refait tous les backtests -> reports/RESULTATS.md
python -m trader signal     # exposition cible du jour
```

## Connecter Phantom

1. Dans Phantom, **crée un nouveau compte** réservé au bot (ne prends pas ton compte principal).
2. Envoie-y des USDC (et/ou du SOL) plus **~0,05 SOL** pour les frais réseau.
3. Phantom → Paramètres → ce compte → **Afficher la clé privée**, puis copie-la.
4. `cp .env.example .env` et colle la clé dans `PHANTOM_PRIVATE_KEY=`. Le fichier `.env` est ignoré par git.
   Ne l'envoie jamais à personne : qui a cette clé a les fonds.
5. Mets un RPC sérieux dans `SOLANA_RPC_URL` (Helius, QuickNode… le RPC public refuse vite les requêtes).
6. `python -m trader balance` pour vérifier que le bot voit bien le wallet.

## Lancer

```bash
# 1) Mode papier (aucun vrai trade) : laisse-le tourner quelques semaines
python -m trader run

# 2) Mode réel, en commençant petit (plafond 100 $ par swap, 50 % max en SOL)
#    après avoir décommenté TRADER_LIVE_CONFIRM dans .env
python -m trader run --live --max-trade-usd 100 --max-exposure 0.5
```

Le bot doit tourner en continu (un serveur, un Raspberry Pi, ou `--once` dans un cron toutes les 15 min).
Il vérifie toutes les 5 min s'il y a une nouvelle bougie journalière, et ne trade qu'une fois par jour au plus.

- **Arrêt d'urgence** : `touch state/STOP`. Le bot ne fait plus rien. Supprime le fichier pour reprendre.
- **Disjoncteur déclenché** : le bot passe en USDC et s'arrête. Pour reprendre, mets `"halted": false` dans `state/state.json`.
- **Historique** : `state/journal.csv`.

## Structure

```
trader/
  system.py          le système (une seule fonction, utilisée par le backtest ET le bot)
  strategies/        règles de tendance, ensemble, module ML (recherche)
  backtest.py        simulateur : décision à la clôture, exécution à l'ouverture suivante, frais
  metrics.py         Sharpe, Sortino, drawdown, PSR / Sharpe dégonflé
  validation.py      walk-forward, bootstrap
  evaluate.py        protocole d'évaluation complet -> reports/
  live/              wallet Phantom, client Jupiter, RPC Solana, bot + garde-fous
tests/               40 tests : absence de look-ahead, exactitude du moteur, signature, garde-fous du bot
```

## Limites connues

- Données : Yahoo Finance (prix agrégé SOL-USD). Le prix réel sur Jupiter peut s'en écarter un peu ; le bot refuse de trader si l'écart dépasse 3 %.
- Seulement ~46 trades en 6 ans : l'échantillon est petit et les résultats ont une grande marge d'erreur.
- Les API Jupiter et Solana n'étaient pas accessibles depuis l'environnement de développement : la partie réelle est
  testée avec des simulations (signature réelle des transactions comprise), pas sur la blockchain. **Commence en mode papier,
  puis en réel avec un tout petit montant**, et vérifie les premières transactions sur solscan.io.
- Fiscalité : chaque swap est une cession imposable dans la plupart des pays. Le journal t'aidera à déclarer.
