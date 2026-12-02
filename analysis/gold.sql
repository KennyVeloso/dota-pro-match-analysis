WITH observations AS (
    SELECT CAST(substr(date, 1, 4) AS INTEGER) AS year, 10 AS minute, gold10 AS lead, radiant_win FROM matches
    UNION ALL
    SELECT CAST(substr(date, 1, 4) AS INTEGER), 20, gold20, radiant_win FROM matches
    UNION ALL
    SELECT CAST(substr(date, 1, 4) AS INTEGER), 30, gold30, radiant_win FROM matches
), leaders AS (
    SELECT year, minute,
           CASE WHEN abs(lead) < 1000 THEN 'under1k'
                WHEN abs(lead) < 3000 THEN '1to3k'
                WHEN abs(lead) < 5000 THEN '3to5k'
                ELSE '5kplus' END AS band,
           ((lead > 0) = radiant_win) AS won
    FROM observations
    WHERE lead IS NOT NULL AND lead <> 0
), by_size AS (
    SELECT year, minute, band, COUNT(*) AS n, SUM(won) AS wins
    FROM leaders GROUP BY year, minute, band
), all_years AS (
    SELECT year, minute, band, n, wins FROM by_size
    UNION ALL
    SELECT 0, minute, band, SUM(n), SUM(wins)
    FROM by_size GROUP BY minute, band
)
SELECT year, minute, band, n, wins FROM all_years
UNION ALL
SELECT year, minute, 'all', SUM(n), SUM(wins) FROM all_years GROUP BY year, minute
ORDER BY year, minute, band;
