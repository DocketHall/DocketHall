# Load test

What one small server can carry, measured on 2026-12-23 with `scripts/load-test/run.sh`. It starts its own database, API and web server with the limits in `docker-stack.yml` (API: 2 processors, 1.5 GB; database: 1 processor, 512 MB), fills in a made-up city, and removes everything afterwards. The numbers come from a developer's computer, so compare them with each other, not with a real server.

```bash
docker build -t dh-api --target prod api && docker build -t dh-web web
scripts/load-test/run.sh packets dh-api dh-web
BUYERS=1500 scripts/load-test/run.sh spots dh-api dh-web
```

## Agenda packets beside other visitors

26 people use the calendar, meetings, search, transparency, My Account and the staff bell. Meanwhile six agendas are published at once, each with a 200-page packet of text and photos (49 MB).

| | Before | After |
| --- | --- | --- |
| 26 visitors, no packets | Some requests failed after 10 seconds | None failed; half answered within 9 to 36 ms |
| Two or six packets at once | The API ran out of memory and stopped | It kept running |
| Visitors' requests that failed during six packets | All, once it stopped | 0 of 4,150 |
| Slowest visitor's request during six packets | | 0.8 seconds |
| Packets made | 0 of 6 | 6 of 6, the last after 86 seconds |
| 20 people download a stored packet at once | | 3.8 seconds each at most; none failed |

What changed: a request uses one database connection, not several; long PDFs are typeset in a process of their own, one packet at a time; stored packets are sent in pieces; and published packets wait in a queue that tries again.

Memory peaked at 1,531 of 1,536 MB. That figure includes file cache, which Linux gives back when it is needed, so it does not show how much room is left.

## Pick-a-Spot opening

400 spots go on sale. Everyone arrives within 10 seconds, opens the map, holds a spot, applies and chooses to pay later. No spot was held twice in any run.

| Buyers | Reserved | Failed requests | Time for a step (half of requests) |
| --- | --- | --- | --- |
| 500 | 400 | 0 | 0.75 seconds |
| 1,500, before | 374 to 382 | About 400 | |
| 1,500, after | 400 | 0 | 6 to 9 seconds |
| 3,000 | 349 | About 1,300 | Too many for one server |

What changed: the web server and the API may keep more connections open.

- **More processors do not help.** With twice the processors, 1,500 buyers waited as long as before. The API is one Python process and kept 1.2 to 1.3 processors busy; the database kept 0.4 busy. A faster processor, or less work for each request, would help.
- **Buyers who share an internet address can now reserve.** With 300 buyers behind 10 addresses, as in an office or on some mobile networks, 34 reserved a spot before and 272 do now. One reservation is three requests, and all of them used to count toward one limit for each address. Now new holds have a limit of 60 in 5 minutes, and the steps that follow count apart. The other 28 buyers reached that limit, because a try for a spot that was just taken counts too. Since then, a city without a mail server, as in this test, keeps at most 20 spots for each address for buyers who pay later, so more of them would be refused at that step. Paying by card was not measured; it has a limit of 20 checkouts a minute for each address.

## Not measured

A real server, a real network, card payments through Stripe, several cities at once, and accessibility checks of uploaded PDFs.
