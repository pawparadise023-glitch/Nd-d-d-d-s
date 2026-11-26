# Résultats des backtests — SOL Trend Guardian
_Généré le 2026-11-26 17:02 UTC. Capital de départ simulé : 10 000 $. Coûts : 5 pb de frais + 8 pb de slippage par ordre + 0.01 $ de frais réseau._
## 1. Résultat principal (SOL/USDC, décisions journalières)
| Test | Période | Fin | Rendement | CAGR | Sharpe | Max DD | Trades | % gagnants | Profit factor | Temps investi | Frais/an |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Bot - historique complet | 2020-08-18 | 2026-11-25 | +2506.0% | +68.1% | 1.40 | -46.7% | 46 | 28% | 2.54 | 50% | 1.10% |
| Buy & hold SOL | 2020-08-17 | 2026-11-25 | +2164.5% | +64.4% | 1.00 | -96.3% | 0 | - | - | - | 0.00% |
| Bot - période de dev | 2020-08-18 | 2026-05-25 | +2439.6% | +75.2% | 1.47 | -46.4% | 44 | 27% | 2.56 | 51% | 1.13% |
| Buy & hold (dev) | 2020-08-17 | 2026-05-25 | +2634.8% | +77.4% | 1.07 | -96.3% | 0 | - | - | - | 0.00% |
| Bot - COFFRE-FORT (jamais vu) | 2026-05-26 | 2026-11-25 | +3.1% | +6.2% | 0.35 | -17.1% | 2 | 50% | 2.70 | 39% | 0.74% |
| Buy & hold (coffre-fort) | 2026-05-25 | 2026-11-25 | -17.3% | -31.4% | -0.35 | -43.7% | 0 | - | - | - | 0.00% |

### Fenêtres récentes (sans la bulle de 2021)
| Test | Période | Fin | Rendement | CAGR | Sharpe | Max DD | Trades | % gagnants | Profit factor | Temps investi | Frais/an |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Bot - Depuis août 2022 (après le krach) | 2022-08-18 | 2026-11-25 | +144.0% | +23.2% | 0.72 | -46.7% | 31 | 23% | 1.98 | 52% | 1.17% |
|   buy & hold | 2022-08-17 | 2026-11-25 | +73.9% | +13.8% | 0.59 | -76.3% | 0 | - | - | - | 0.00% |
| Bot - Depuis janv. 2024 | 2024-01-01 | 2026-11-25 | -14.7% | -5.3% | 0.04 | -46.7% | 23 | 26% | 0.67 | 54% | 1.36% |
|   buy & hold | 2023-12-31 | 2026-11-25 | -30.7% | -11.9% | 0.23 | -76.3% | 0 | - | - | - | 0.00% |
| Bot - 12 derniers mois | 2025-11-25 | 2026-11-25 | -5.9% | -5.9% | -0.18 | -17.1% | 8 | 12% | 0.43 | 28% | 0.82% |
|   buy & hold | 2025-11-24 | 2026-11-25 | -49.2% | -49.1% | -0.78 | -57.6% | 0 | - | - | - | 0.00% |

## 2. Année par année
| Année | Bot | Buy & hold | Pire baisse bot | Pire baisse B&H |
|---|---|---|---|---|
| 2020 | -21% | -51% | -36% | -75% |
| 2021 | +1266% | +11171% | -20% | -58% |
| 2022 | -2% | -94% | -10% | -95% |
| 2023 | +175% | +919% | -28% | -45% |
| 2024 | +20% | +86% | -36% | -38% |
| 2025 | -21% | -34% | -26% | -60% |
| 2026 | -6% | -43% | -17% | -58% |

## 3. Walk-forward (paramètres choisis uniquement avec le passé)
| Test | Période | Fin | Rendement | CAGR | Sharpe | Max DD | Trades | % gagnants | Profit factor | Temps investi | Frais/an |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Walk-forward (params ré-optimisés tous les 6 mois) | 2022-08-18 | 2026-11-25 | +50.4% | +10.0% | 0.43 | -68.6% | 41 | 15% | 1.19 | 57% | 1.53% |
| Système figé (même période) | 2022-08-18 | 2026-11-25 | +144.0% | +23.2% | 0.72 | -46.7% | 31 | 23% | 1.98 | 52% | 1.17% |
| Buy & hold (même période) | 2022-08-17 | 2026-11-25 | +73.9% | +13.8% | 0.59 | -76.3% | 0 | - | - | - | 0.00% |

Paramètres choisis à chaque étape : 2022-08-18 → scale 1.0, filtre BTC 1.0, 2023-02-16 → scale 1.0, filtre BTC 1.0, 2023-08-17 → scale 1.0, filtre BTC 1.0, 2024-02-15 → scale 2.0, filtre BTC 1.0, 2024-08-15 → scale 0.5, filtre BTC 1.0, 2025-02-13 → scale 0.5, filtre BTC 1.0, 2025-08-14 → scale 0.5, filtre BTC 1.0, 2026-02-12 → scale 0.5, filtre BTC 0.0, 2026-08-13 → scale 2.0, filtre BTC 1.0

## 4. Robustesse
| Test | Période | Fin | Rendement | CAGR | Sharpe | Max DD | Trades | % gagnants | Profit factor | Temps investi | Frais/an |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ETH (mêmes règles) | 2018-03-19 | 2026-11-25 | +1576.9% | +38.3% | 1.02 | -35.6% | 54 | 31% | 2.60 | 50% | 1.13% |
|   buy & hold ETH | 2018-03-18 | 2026-11-25 | +208.9% | +13.8% | 0.57 | -89.7% | 0 | - | - | - | 0.00% |
| BTC (mêmes règles, sans filtre) | 2015-01-25 | 2026-11-25 | +11487.6% | +49.4% | 1.23 | -42.7% | 55 | 33% | 3.65 | 73% | 0.90% |
|   buy & hold BTC | 2015-01-24 | 2026-11-25 | +24278.1% | +59.1% | 1.04 | -83.4% | 0 | - | - | - | 0.00% |
| SOL frais x2 (26 pb/ordre) | 2020-08-18 | 2026-11-25 | +2331.5% | +66.3% | 1.38 | -48.4% | 46 | 28% | 2.43 | 50% | 2.20% |
| SOL frais x3 (39 pb/ordre) | 2020-08-18 | 2026-11-25 | +2168.7% | +64.5% | 1.35 | -50.1% | 46 | 26% | 2.33 | 50% | 3.30% |
| SOL exécution 1 jour en retard | 2020-08-18 | 2026-11-25 | +2559.2% | +68.7% | 1.40 | -52.8% | 46 | 37% | 2.23 | 50% | 1.10% |
| SOL décisions toutes les 4h | 2025-04-06 | 2026-11-26 | +11.1% | +6.6% | 0.37 | -20.4% | 34 | 29% | 1.27 | 36% | 3.26% |
|   buy & hold (même période) | 2025-04-05 | 2026-11-26 | -41.2% | -27.7% | -0.14 | -75.3% | 0 | - | - | - | 0.00% |

### Sensibilité aux paramètres (historique complet SOL)
| Paramètre | Valeur | Sharpe | CAGR | Max DD |
|---|---|---|---|---|
| scale | 0.5 | 1.47 | +73.3% | -47.3% |
| scale | 0.75 | 1.25 | +56.4% | -59.1% |
| scale | 1.0 **(défaut)** | 1.40 | +68.1% | -46.7% |
| scale | 1.5 | 1.39 | +68.3% | -47.8% |
| scale | 2.0 | 1.27 | +63.0% | -60.6% |
| btc_filter | 0.0 | 1.26 | +61.2% | -50.8% |
| btc_filter | 0.5 | 1.31 | +63.5% | -49.1% |
| btc_filter | 1.0 **(défaut)** | 1.40 | +68.1% | -46.7% |
| vol_target | None | 1.46 | +109.5% | -65.8% |
| vol_target | 0.7 | 1.28 | +48.1% | -42.1% |
| vol_target | 0.9 **(défaut)** | 1.40 | +68.1% | -46.7% |
| vol_target | 1.2 | 1.46 | +89.3% | -50.1% |
| atr_mult | None | 1.39 | +67.5% | -45.8% |
| atr_mult | 3.0 | 1.37 | +64.8% | -38.5% |
| atr_mult | 4.0 | 1.42 | +69.0% | -44.8% |
| atr_mult | 6.0 **(défaut)** | 1.40 | +68.1% | -46.7% |
| atr_mult | 8.0 | 1.39 | +67.5% | -45.8% |
| rebalance_band | 0.05 | 1.39 | +66.1% | -46.5% |
| rebalance_band | 0.1 **(défaut)** | 1.40 | +68.1% | -46.7% |
| rebalance_band | 0.2 | 1.39 | +66.2% | -46.7% |

## 5. Statistiques
- Probabilité que le Sharpe réel soit > 0 (PSR) : **100.0%**
- Sharpe « dégonflé » pour 250 configurations essayées pendant le dev (DSR) : **48.3%**
- PSR sur le coffre-fort seul (6 mois, peu de données) : 59.8%
- Simulation d'**une année** (bootstrap par blocs de 20 jours) : probabilité de perte 17%, médiane +61%, 5 % pire cas -25%, 5 % meilleur cas +340%, pire baisse médiane -27% (5 % pire cas -45%) — optimiste car inclut 2021
- Même simulation à partir des seules données depuis août 2022 : probabilité de perte 35%, médiane +19%, 5 % pire cas -37%, 5 % meilleur cas +182%

## 6. Signal du jour

Bougie du 2026-11-25 (SOL 70.39 $) : exposition cible **0%** en SOL, le reste en USDC.
