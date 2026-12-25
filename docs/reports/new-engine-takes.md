# Do four takes of the new engine, voted, beat one? CANNOT TELL

2026-12-25. Bars from BRIEF.md, unmoved; rule chosen in CHOICE.md before any of the 24 songs was scored; one reading, no second.

**Guitar, 24 songs, F1@50, the vote minus the mean of its four takes: +0.0092, 95 % [+0.0041, +0.0152].** "Build it" needed a mean of +0.010 and
"don't" a high end below it, so neither holds. The other two conditions of "build it" are met: the low end is above 0, and hand is
+0.0168 [+0.0061, +0.0268]. The gain is probably real and small. It is a miss by 0.0008, and still a miss.

## What the vote does
Seed 1's chart is the base. A slot stays when 2 of 4 takes have it; one the base lacks comes in when the other 3 all have it.
On guitar it took out 1032 onsets over the 24 songs and put in 386.

| guitar, 24 songs | vote minus the takes' mean | vote minus seed 1 alone |
|---|---|---|
| F1@50 | +0.0092 [+0.0041, +0.0152] | +0.0062 [+0.0013, +0.0137] |
| hand | +0.0168 [+0.0061, +0.0268] | +0.0048 [-0.0002, +0.0094] |

- The gain is precision: +0.0160 [+0.0082, +0.0247]. Recall is level: -0.0001 [-0.0043, +0.0040].
- Notes a second: takes 4.42, vote 4.32, human 4.11.
- Repeats kept: -0.037 [-0.135, +0.053], 14 songs with any; nothing shown. Repeats the human does not make: 2.4 to 2.0 a song.
- Better on 17 songs, worse on 7. Worst song f18, -0.007; best f24, +0.060.
- Ceiling, the best of the four picked with the human chart: +0.0178 [+0.0133, +0.0230]. The vote gets about half of it, and is above the best take on 5 songs.
- Six songs have a take more than 0.03 under their own mean (f01, f03, f04, f11, f15, f24). The vote is under by that much on none. In all six the bad take was
  seed 2 or 4, never the base, so how the vote does with a bad base is not shown on guitar.
- **Bass, 9 songs (no bar):** F1@50 +0.0049 [+0.0002, +0.0103], hand +0.0036 [-0.0153, +0.0237]; against seed 1 alone F1@50 +0.0156 [+0.0032, +0.0316].
  Two songs have a bad take (f01, f13); in f13 it is the base, and the vote ends at the takes' mean (0.833), not under it.
- Time on this machine: the first guitar take 209 s with separation and beats, a later one 44 s (bass 34 s), not the brief's 30 s. Three more takes are about 130 s for guitar,
  some 230 s with bass. Other agents' light jobs ran beside them.

## What 24 songs can show
Standard error 0.0030 (guitar F1@50). A true difference of 0.0087 is found above 0 four times in five (paired t, 23 degrees of freedom: (2.07 + 0.86) x SE).
The bar asks more, a mean of 0.010: a true gain of exactly 0.010 passes only half the time, and about 0.0125 is needed to pass four times in five.
So this set could not settle a gain near 0.01 either way.

## What could make it wrong
1. **Part of the gain is seed 1's luck.** The vote starts from seed 1 and keeps its frets, and on these songs seed 1 happens to be better than the four's mean: hand +0.0120
   [+0.0042, +0.0203], F1@50 +0.0030 [-0.0017, +0.0079]. Most of the hand gain is that. Against seed 1 alone it is F1@50 +0.006, hand +0.005. On a new song seed 1
   is not better than another take, so a user can expect a gain between the two: F1@50 +0.006 to +0.009.
   On bass seed 1 was the worst of the four, so there the same thing works the other way.
2. **One song carries a quarter of it.** Without f24 the mean is +0.0070 [+0.0031, +0.0109]. The median song gains +0.0086.
3. **The choice of rule was a judgement on thin evidence.** On the six public songs vote was +0.0076, splice +0.0023, medoid 0.0000 on guitar F1@50, and vote's lead was mostly
   one song. The brief preferred the simpler rule when close; I judged that medoid had shown no gain to test. The other two were not scored on the 24.
4. Without the fair test's four flagged songs: +0.0104 [+0.0044, +0.0174]. Not the bar, and not a reason to read it as "build it".
5. The songs are not untouched: seeds 1 and 2 were scored in the fair test, and its report was read before the choice. It says nothing about combining takes.
6. F1@50 is agreement with one person's chart. Nobody has played a voted chart. The frets come from different takes where a slot was added.

## How it was made
- Takes: seeds 1 to 4, run.py, 132 runs, no failure, one boot for all 24 songs (state/*.json). Seeds 1 and 2 are byte-identical to the fair test's (66 of 66 charts, title apart). The takes of each
  part have the same tempo map; rule.py refuses otherwise.
- Scorer: the fair test's own pinned copy of feel.py (SHA-256 498add81..., in the feel-scorer worktree), as fair_run.py calls it. The f3-pipeline copy is newer; read side by side, F1@50 and
  hand are computed the same way, but it was not run. Precision and recall are worked back from F1@50 and the onset counts.
- Intervals: 10,000 draws of songs, seed 1. Extra figures (extra.py) read step2.json only.
- Choices the brief left open: medoid's F1 is over (slot, fret) pairs; star power dropped; a sustain is cut where an added note would fall inside it; splice uses the engine's own guitar sections.
- One fix, on the public songs, before the choice: the engine writes no sections in a bass chart, so splice did nothing there; it now takes the guitar chart's.
- Checked: one take through rule.py comes back with the same notes, states and sustains (8 of 8 charts of one public song), and a vote's slots, frets and states are as defined (2 of 2).
- The rule, the scripts, the charts and the scores are kept on the evaluation machine, not here.

## Song by song (step2.txt)
### guitar, 24 songs

| song | takes 1-4 F1 | mean | rule | diff | best | hand mean | rule | P mean / rule | R mean / rule | onsets mean / rule / human | repeats mean / rule |
|---|---|---|---|---|---|---|---|---|---|---|---|
| f01 | 0.775 0.736 0.758 0.699 | 0.742 | 0.774 | +0.032 | 0.775 | 0.355 | 0.410 | 0.722 / 0.778 | 0.765 / 0.770 | 789 / 733 / 718 | - / - |
| f02 | 0.941 0.939 0.938 0.975 | 0.949 | 0.946 | -0.003 | 0.975 | 0.689 | 0.717 | 0.972 / 0.985 | 0.926 / 0.909 | 914 / 886 / 960 | - / - |
| f03 | 0.811 0.822 0.785 0.760 | 0.794 | 0.814 | +0.019 | 0.822 | 0.332 | 0.358 | 0.764 / 0.805 | 0.829 / 0.822 | 1088 / 1021 / 1000 | 0.54 / 0.82 |
| f04 | 0.838 0.799 0.851 0.863 | 0.838 | 0.831 | -0.007 | 0.863 | 0.243 | 0.252 | 0.781 / 0.786 | 0.904 / 0.882 | 776 / 752 / 670 | 0.00 / 0.00 |
| f05 | 0.871 0.860 0.869 0.876 | 0.869 | 0.875 | +0.005 | 0.876 | 0.427 | 0.430 | 0.861 / 0.858 | 0.878 / 0.892 | 650 / 662 / 637 | 0.00 / 0.00 |
| f06 | 0.913 0.914 0.910 0.914 | 0.913 | 0.912 | -0.001 | 0.914 | 0.108 | 0.102 | 0.886 / 0.884 | 0.942 / 0.941 | 2179 / 2181 / 2048 | - / - |
| f07 | 0.508 0.549 0.512 0.547 | 0.529 | 0.524 | -0.005 | 0.549 | 0.160 | 0.173 | 0.396 / 0.389 | 0.800 / 0.801 | 622 / 632 / 307 | - / - |
| f08 | 0.833 0.847 0.841 0.845 | 0.841 | 0.837 | -0.004 | 0.847 | 0.566 | 0.574 | 0.880 / 0.882 | 0.806 / 0.797 | 729 / 719 / 796 | - / - |
| f09 | 0.860 0.824 0.845 0.832 | 0.840 | 0.853 | +0.013 | 0.860 | 0.226 | 0.220 | 0.831 / 0.856 | 0.850 / 0.850 | 908 / 874 / 862 | 0.19 / 0.12 |
| f10 | 0.887 0.879 0.889 0.898 | 0.888 | 0.903 | +0.015 | 0.898 | 0.583 | 0.607 | 0.864 / 0.894 | 0.914 / 0.913 | 1114 / 1074 / 1052 | - / - |
| f11 | 0.839 0.786 0.870 0.798 | 0.823 | 0.837 | +0.013 | 0.870 | 0.514 | 0.569 | 0.736 / 0.764 | 0.938 / 0.924 | 540 / 509 / 421 | - / - |
| f12 | 0.927 0.930 0.921 0.939 | 0.929 | 0.931 | +0.002 | 0.939 | 0.696 | 0.698 | 0.917 / 0.921 | 0.942 / 0.941 | 1900 / 1888 / 1845 | 0.07 / 0.04 |
| f13 | 0.855 0.850 0.858 0.880 | 0.861 | 0.859 | -0.002 | 0.880 | 0.312 | 0.312 | 0.880 / 0.868 | 0.842 / 0.849 | 711 / 727 / 743 | 0.50 / 0.00 |
| f14 | 0.816 0.822 0.795 0.813 | 0.811 | 0.821 | +0.010 | 0.822 | 0.284 | 0.316 | 0.744 / 0.762 | 0.892 / 0.890 | 1101 / 1073 / 919 | 0.10 / 0.00 |
| f15 | 0.952 0.956 0.963 0.916 | 0.947 | 0.961 | +0.015 | 0.963 | 0.656 | 0.685 | 0.951 / 0.956 | 0.943 / 0.967 | 1069 / 1090 / 1078 | 0.11 / 0.00 |
| f16 | 0.953 0.918 0.944 0.961 | 0.944 | 0.955 | +0.011 | 0.961 | 0.569 | 0.612 | 0.941 / 0.963 | 0.948 / 0.946 | 2310 / 2249 / 2289 | 0.53 / 0.25 |
| f17 | 0.888 0.869 0.874 0.886 | 0.879 | 0.892 | +0.013 | 0.888 | 0.526 | 0.566 | 0.816 / 0.840 | 0.953 / 0.952 | 632 / 613 / 541 | - / - |
| f18 | 0.899 0.904 0.913 0.924 | 0.910 | 0.903 | -0.007 | 0.924 | 0.464 | 0.447 | 0.875 / 0.861 | 0.948 / 0.949 | 1018 / 1035 / 939 | - / - |
| f19 | 0.866 0.880 0.850 0.846 | 0.861 | 0.861 | +0.001 | 0.880 | 0.521 | 0.513 | 0.860 / 0.879 | 0.861 / 0.845 | 954 / 915 / 952 | 0.49 / 0.67 |
| f20 | 0.936 0.938 0.934 0.950 | 0.940 | 0.946 | +0.007 | 0.950 | 0.511 | 0.576 | 0.948 / 0.961 | 0.931 / 0.932 | 982 / 970 / 1000 | 0.38 / 0.38 |
| f21 | 0.781 0.775 0.769 0.765 | 0.773 | 0.780 | +0.007 | 0.781 | 0.460 | 0.411 | 0.664 / 0.674 | 0.923 / 0.924 | 902 / 890 / 649 | 0.11 / 0.14 |
| f22 | 0.934 0.936 0.901 0.932 | 0.926 | 0.937 | +0.012 | 0.936 | 0.563 | 0.577 | 0.947 / 0.956 | 0.906 / 0.919 | 1143 / 1148 / 1195 | 0.25 / 0.25 |
| f23 | 0.967 0.952 0.936 0.964 | 0.955 | 0.970 | +0.015 | 0.967 | 0.570 | 0.575 | 0.960 / 0.978 | 0.950 / 0.961 | 1120 / 1112 / 1132 | - / - |
| f24 | 0.746 0.817 0.800 0.696 | 0.765 | 0.825 | +0.060 | 0.817 | 0.229 | 0.265 | 0.664 / 0.743 | 0.914 / 0.927 | 1306 / 1161 / 931 | 0.03 / 0.11 |

- f1: +0.0092 [+0.0041, +0.0152] n=24, SE 0.0030, better/worse 17/7, found 4 times in 5: 0.0087
- hand: +0.0168 [+0.0061, +0.0268] n=24, SE 0.0053, better/worse 18/6, found 4 times in 5: 0.0156
- P: +0.0160 [+0.0082, +0.0247] n=24, SE 0.0044, better/worse 19/5, found 4 times in 5: 0.0127
- R: -0.0001 [-0.0043, +0.0040] n=24, SE 0.0022, better/worse 12/12, found 4 times in 5: 0.0065
- rep: -0.0369 [-0.1351, +0.0528] n=14, SE 0.0501, better/worse 4/6, found 4 times in 5: 0.1517
- n ratio: -0.0213 [-0.0342, -0.0091] n=24, SE 0.0066, better/worse 7/17, found 4 times in 5: 0.0193
- f1 over seed 1: +0.0062 [+0.0013, +0.0137] n=24, SE 0.0034, better/worse 17/7, found 4 times in 5: 0.0099
- hand over seed 1: +0.0048 [-0.0002, +0.0094] n=24, SE 0.0025, better/worse 17/7, found 4 times in 5: 0.0073
- ceiling f1: +0.0178 [+0.0133, +0.0230] n=24, SE 0.0025, better/worse 24/0, found 4 times in 5: 0.0074
- within-song sd of a take's F1: 0.0209
- songs with a take .03 under their mean: [('f01', [4], 'rule avoids it'), ('f03', [4], 'rule avoids it'), ('f04', [2], 'rule avoids it'), ('f11', [2], 'rule avoids it'), ('f15', [4], 'rule avoids it'), ('f24', [4], 'rule avoids it')] | rule itself .03 under: []


### bass, 9 songs

| song | takes 1-4 F1 | mean | rule | diff | best | hand mean | rule | P mean / rule | R mean / rule | onsets mean / rule / human | repeats mean / rule |
|---|---|---|---|---|---|---|---|---|---|---|---|
| f01 | 0.933 0.913 0.933 0.886 | 0.916 | 0.932 | +0.016 | 0.933 | 0.652 | 0.684 | 0.871 / 0.891 | 0.967 / 0.977 | 668 / 660 / 602 | - / - |
| f04 | 0.977 0.984 0.985 0.977 | 0.981 | 0.984 | +0.003 | 0.985 | 0.898 | 0.890 | 0.979 / 0.981 | 0.982 / 0.987 | 749 / 751 / 747 | 0.03 / 0.03 |
| f07 | 0.786 0.841 0.782 0.818 | 0.807 | 0.828 | +0.021 | 0.841 | 0.250 | 0.276 | 0.762 / 0.777 | 0.865 / 0.886 | 344 / 341 / 299 | 0.00 / 0.00 |
| f08 | 0.868 0.888 0.881 0.887 | 0.881 | 0.884 | +0.003 | 0.888 | 0.465 | 0.431 | 0.871 / 0.886 | 0.891 / 0.882 | 632 / 615 / 618 | 0.15 / 0.40 |
| f10 | 0.919 0.914 0.913 0.915 | 0.915 | 0.918 | +0.003 | 0.919 | 0.428 | 0.419 | 0.972 / 0.972 | 0.865 / 0.869 | 992 / 996 / 1114 | - / - |
| f13 | 0.767 0.862 0.861 0.836 | 0.831 | 0.833 | +0.001 | 0.862 | 0.474 | 0.449 | 1.000 / 1.000 | 0.713 / 0.713 | 637 / 637 / 893 | - / - |
| f19 | 0.887 0.897 0.898 0.893 | 0.894 | 0.896 | +0.002 | 0.898 | 0.540 | 0.512 | 0.874 / 0.881 | 0.915 / 0.911 | 918 / 906 / 876 | 0.75 / 0.80 |
| f21 | 0.972 0.970 0.972 0.972 | 0.972 | 0.972 | +0.001 | 0.972 | 0.752 | 0.813 | 1.000 / 1.000 | 0.945 / 0.946 | 836 / 837 / 885 | 1.00 / 1.00 |
| f22 | 0.856 0.850 0.879 0.870 | 0.864 | 0.858 | -0.006 | 0.879 | 0.548 | 0.565 | 0.935 / 0.916 | 0.804 / 0.807 | 648 / 663 / 752 | 0.82 / 0.29 |

- f1: +0.0049 [+0.0002, +0.0103] n=9, SE 0.0028, better/worse 8/1, found 4 times in 5: 0.0088
- hand: +0.0036 [-0.0153, +0.0237] n=9, SE 0.0107, better/worse 4/5, found 4 times in 5: 0.0343
- P: +0.0046 [-0.0031, +0.0114] n=9, SE 0.0039, better/worse 8/1, found 4 times in 5: 0.0126
- R: +0.0033 [-0.0018, +0.0089] n=9, SE 0.0029, better/worse 7/2, found 4 times in 5: 0.0092
- rep: -0.0393 [-0.2595, +0.1250] n=6, SE 0.1069, better/worse 2/1, found 4 times in 5: 0.3730
- n ratio: -0.0036 [-0.0122, +0.0053] n=9, SE 0.0047, better/worse 4/4, found 4 times in 5: 0.0150
- f1 over seed 1: +0.0156 [+0.0032, +0.0316] n=9, SE 0.0078, better/worse 7/2, found 4 times in 5: 0.0248
- hand over seed 1: +0.0201 [+0.0042, +0.0405] n=9, SE 0.0100, better/worse 7/2, found 4 times in 5: 0.0318
- ceiling f1: +0.0131 [+0.0062, +0.0214] n=9, SE 0.0041, better/worse 9/0, found 4 times in 5: 0.0132
- within-song sd of a take's F1: 0.0201
- songs with a take .03 under their mean: [('f01', [4], 'rule avoids it'), ('f13', [1], 'rule avoids it')] | rule itself .03 under: []

seconds: guitar seed 1 (with separation and beats) 209 ; a later take, guitar 43.5 bass 34.0
warnings: {}

## The public songs, step 1 (difference from the four takes' mean, seeds 1-4 / 5-8 / both)

| rule | guitar F1@50 (6 songs) | guitar hand | P both | R both | repeats both | notes both | bass F1@50 (5 songs) | bass hand both |
|---|---|---|---|---|---|---|---|---|
| vote | +.0113 / +.0038 / +.0076 | -.0058 / -.0303 / -.0181 | +.0118 | +.0012 | -.012 | -1.4 % | -.0109 / +.0002 / -.0054 | +.0115 |
| medoid | -.0055 / +.0056 / .0000 | +.0225 / +.0265 / +.0245 | +.0021 | -.0003 | +.013 | -0.1 % | +.0535 / -.0055 / +.0240 | +.0342 |
| splice | +.0016 / +.0030 / +.0023 | -.0041 / +.0196 / +.0078 | +.0016 | +.0033 | +.040 | +0.1 % | -.0211 / -.0054 / -.0133 | -.0037 |

## At the landing (the orchestrator, 2026-12-25)

The bar stands: not built. A person who charts once gets one take, and against that the vote gains 0.006 to 0.009 for two to four more
minutes a song; nobody has shown that this can be felt. It is kept as `inconclusive` in PROGRESS with what would reopen it.
