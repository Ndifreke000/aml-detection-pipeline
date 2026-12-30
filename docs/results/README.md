# Results

All data is **synthetic**. 5,078,345 payments between 515,088 accounts, of which 5,177 are laundering.

## The model

It learned from 2022-09-01 to 2022-09-06, was tuned on 2022-09-07 to 2022-09-08, and was tested once on 2022-09-09 to 2022-09-10: 862,792 payments, 956 of them laundering.

| | Model | Simple rule | Guessing |
|---|---|---|---|
| PR-AUC (1 is perfect) | **0.484** | 0.012 | 0.0011 |
| Right in the top 100 alerts | **99** | 0 | 0.1 |
| Right in the top 500 alerts | **366** | 9 | 0.6 |
| Right in the top 1000 alerts | **464** | 16 | 1.1 |

The simple rule is: largest ACH payments first.

At the threshold chosen on the tuning days, the model raises 817 alerts. 54% are right, and they catch 46% of the laundering (F1 0.50).

![Precision and recall](precision_recall.png)

**What it relies on most**, from SHAP values on the 2,000 highest scores: `payment_format`, `is_new_pair`, `amount_usd`, `sender_in_count_4d`, `receiver_in_count_4d`, `sender_out_count_4d`.

## The pattern rules

Tuned on the first days only. The fair test is the last column: alerts that end on or after 2022-09-07. An alert is right when at least half of its payments are laundering.

| Pattern | Alerts | Right | Alerts on unseen days | Right |
|---|---|---|---|---|
| Cycle | 16 | 16 | 9 | 9 |
| Fan-in | 413 | 53 | 170 | 31 |
| Fan-out | 60 | 59 | 40 | 40 |
| Scatter-gather | 21 | 21 | 13 | 13 |

Together the rules flag 1,328 of the 5,177 laundering payments (26%).

IBM also lists each scheme it planted. A scheme counts as found when at least half of its payments were flagged.

| Scheme in the data | Planted | Found |
|---|---|---|
| Bipartite | 49 | 0 |
| Cycle | 54 | 14 |
| Fan-in | 40 | 17 |
| Fan-out | 48 | 21 |
| Gather-scatter | 51 | 19 |
| Random | 41 | 1 |
| Scatter-gather | 44 | 23 |
| Stack | 43 | 1 |

## One case, step by step

The longest cycle the rules found.

![A cycle of payments](cycle.png)

| When | From | To | Paid | In US dollars | Laundering? |
|---|---|---|---|---|---|
| 01 Sep 01:56 | 013057-80DED0520 | 0211-80A451570 | 26,390.87 Australian Dollar | 18,680 | yes |
| 01 Sep 03:35 | 0211-80A451570 | 0017401-80D179410 | 19,934.49 US Dollar | 19,934 | yes |
| 01 Sep 16:58 | 0017401-80D179410 | 0028663-80A976860 | 28,163.45 Australian Dollar | 19,934 | yes |
| 01 Sep 17:21 | 0028663-80A976860 | 00795-80BAEB330 | 23,674.70 US Dollar | 23,675 | yes |
| 02 Sep 00:27 | 00795-80BAEB330 | 0017753-806D399E0 | 23,102.65 US Dollar | 23,103 | yes |
| 03 Sep 13:44 | 0017753-806D399E0 | 027-80BE74FC0 | 488,461.69 Mexican Peso | 23,103 | yes |
| 03 Sep 18:35 | 027-80BE74FC0 | 0239692-80EA93ED0 | 21,138.93 Swiss Franc | 23,103 | yes |
| 04 Sep 01:34 | 0239692-80EA93ED0 | 001124-8079EC940 | 25,434.28 US Dollar | 25,434 | yes |
| 04 Sep 13:55 | 001124-8079EC940 | 027103-80F93F560 | 19,959.31 Euro | 23,388 | yes |
| 04 Sep 18:29 | 027103-80F93F560 | 013057-80DED0520 | 19,959.31 Euro | 23,388 | yes |

## Limits

- The data is made by a simulator. Real launderers do not follow a script, so real results would be worse.
- Most laundering here uses ACH, which is a quirk of the simulator. The rules look only at ACH, and the model leans on it too.
- 8 days at the end were left out: 1,108 payments, 655 of them laundering. Ordinary payments had stopped there, so any model would look brilliant.
- An alert is a reason for a person to look, never proof.
