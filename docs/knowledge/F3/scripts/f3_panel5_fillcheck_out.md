# F3-PANEL-005 R4 labelled diagnostic: next-row OPEN fills (engine rule, every K line) vs the same row's CLOSE

G0 of each card, engine 1x cost line (costs-1.1.0 SPXO incl. sqrt impact; the cost is quoted on the row's close either way). UNVALIDATED stand-in; not a rule, not a config.

| book | fill | SR 0x | SR 1x | SR 3x | gross USD | cost USD | short/strip legs | wing/cap legs | long call | ES |
|---|---|---|---|---|---|---|---|---|---|---|
| F3-000006 G0 | open (engine) | -0.122 | -0.240 | -0.472 | -315,805 | 304,431 | 319,404 | -218,759 | 0 | -416,450 |
| F3-000006 G0 | close (diagnostic) | -0.131 | -0.249 | -0.482 | -339,093 | 304,431 | 266,245 | -188,888 | 0 | -416,450 |
| F3-000007 G0 | open (engine) | -0.000 | -0.152 | -0.451 | -374 | 149,579 | 276,624 | 17,744 | 313,608 | -608,350 |
| F3-000007 G0 | close (diagnostic) | -0.001 | -0.152 | -0.451 | -874 | 149,579 | 249,028 | 31,124 | 327,324 | -608,350 |

Reading: the difference between the two rows of a book is the open-to-close move of the fill day plus the GTH/RTH print difference; if the close rows were positive and the open rows not, the fill rule would be the cause.
