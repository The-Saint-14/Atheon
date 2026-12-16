# The history world

A town that receives what really happened in England from 1826, on its real dates. The town is invented; the dates and the records are real. Year N of a run is 1826 + N.

## What goes in

| Into the town | When it arrives | Why then |
|---|---|---|
| Crop rotation, iron plough, printing press, steam engine | 1826 (already there) | All in use before 1826 |
| Railway | 1850 | [First public locomotive line 1825](https://en.wikipedia.org/wiki/History_of_rail_transport_in_Great_Britain); a nearly complete network by about 1850 |
| Telegraph | 1852 | [Patented 1837](https://en.wikipedia.org/wiki/Electrical_telegraph); about 2,200 miles of wire by 1852 |
| Vaccination | 1853 | [Free from 1840, compulsory for babies from 1853](https://en.wikipedia.org/wiki/Vaccination_Act) |
| Anaesthetic | 1853 | [Ether and chloroform in the 1840s](https://en.wikipedia.org/wiki/History_of_general_anesthesia); given to Queen Victoria in 1853 |
| Chemical fertiliser | 1855 (judgement) | [Made on an industrial scale from 1842](https://en.wikipedia.org/wiki/Superphosphate), spreading in the 1850s |
| Covered drains, filtered piped water | 1875 | [Public Health Act 1875](https://en.wikipedia.org/wiki/Public_Health_Act_1875) |
| Germ theory | 1884 | [Koch's postulates](https://en.wikipedia.org/wiki/Germ_theory_of_disease); Lister's antiseptic surgery was 1867 |
| Antitoxins | 1895 (judgement) | [Into medical use in the late 1800s](https://en.wikipedia.org/wiki/Diphtheria_antitoxin) |
| Clean-handed midwifery | 1903 | [Midwives Act 1902 in force](https://en.wikipedia.org/wiki/Midwives_Act_1902); Semmelweis showed it in 1847 |
| Electric light, penicillin | 1930, 1945 | After the run ends. [Electricity users: 0.75 million in 1920, 9 million in 1938](https://en.wikipedia.org/wiki/National_Grid_(Great_Britain)) |

| Shock | Deaths per 1,000 that year | Basis |
|---|---|---|
| Cholera 1832 | 2.3 | [More than 55,000 deaths in the UK](https://en.wikipedia.org/wiki/History_of_cholera); population about 24 million. Uncertain |
| Cholera 1849, 1854 | 3.0, 1.1 | [52,000 in England and Wales; 23,000 in Great Britain](https://en.wikipedia.org/wiki/1846%E2%80%931860_cholera_pandemic) |
| Cholera 1866 | 1.0 | Judgement: what is left of the [1848-72 cholera total](https://researchonline.lshtm.ac.uk/id/eprint/4649360/1/536883.pdf) allows up to about 1.5 |
| Smallpox 1871, 1872 | 1.0, 0.8 | [23,000 deaths in 1871](https://wellcomelibrary.org/moh/report/b18045224/32); 1872 is a judgement |
| War 1914-18 | 1.5, then 4.5 a year | [1.9% to 2.2% of the UK population](https://en.wikipedia.org/wiki/World_War_I_casualties), spread by year as a judgement |
| Influenza 1918, 1919 | 2.7, 1.0 | [0.27% in autumn, 0.1% in winter](https://pmc.ncbi.nlm.nih.gov/articles/PMC2596813/) |
| Bad harvests 1875, 1877, 1878, 1879 | - | [The depression of British agriculture](https://en.wikipedia.org/wiki/Great_Depression_of_British_Agriculture), also the source for the rising share of imported grain |

**Births** follow the real records up to 1876. After that the town decides: children who went to school become parents who have fewer children, with a long delay. The rule was shaped on the 1827-1925 records, so the town without Atheon matches them closely by design (28.7 against 28.7 around 1900). With Atheon, earlier schooling means smaller families earlier, whatever the year. Schooling as the cause is our simplification.

This makes population a poor score by itself: a well-guided town can end with fewer people who die much less often. Compare deaths per 1,000 first.

## What it is checked against

Deaths per 1,000 people a year, from the [Registrar General's figures](https://www.ohe.org/wp-content/uploads/2014/07/78-Infant_and_Child_1975.pdf) (Table 1), confirmed against the [1921 Statistical Review](https://archive.org/stream/sid14162510/sid14162510_djvu.txt).
1821 and 1841 are from [Wrigley et al.](https://warwick.ac.uk/fac/soc/economics/research/centres/cage/news/05-02-21-epidemic_disease_and_real_wages_during_the_british_industrial_revolution)

One number was set to match 1827-45. Deaths after 1845 were not used to set it. Average of 40 towns, war deaths left out because the official figures leave out soldiers who died abroad:

| Years | Town | England and Wales |
|---|---:|---:|
| 1827-45 (fitted) | 22.2 | 22.2 |
| 1846-50 | 23.1 | 23.3 |
| 1856-60 | 21.5 | 21.8 |
| 1866-70 | 21.6 | 22.4 |
| 1876-80 | 19.3 | 20.8 |
| 1886-90 | 17.8 | 18.9 |
| 1896-1900 | 17.7 | 17.7 |
| 1906-10 | 16.2 | 14.7 |
| 1921-25 | 15.8 | 12.1 |

Average miss: 0.7 before 1900, 2.0 after. Run `python test_history.py` for every period.

## What it can't tell us

- **After 1900 the town is too deadly.** Real life improved faster than our 16 inventions explain. Better food, housing, wages and nursing are not in the rules.
- **The good match before 1900 is partly easy:** real death rates hardly moved until the 1870s, and births are shaped on the records.
- **After the first comparison I made one change:** fewer births now mean fewer baby deaths, using the 1841-45 table. It added no tuned number, but it was made after seeing the result.
- **Shocks use the national average.** In reality cholera ruined some towns and missed others.
- **How much each invention saves is our judgement,** not a measured fact.
- Emigration is left out, so the town grows about 2.1 times from 1851 to 1901, against 1.8 for England and Wales.

## With Atheon in it

He is not told the year or the country, though he may guess from events. Nothing arrives before its real date unless he taught it, so anything early is his doing.
