-- Measurements for docs/data-notes.md, run against a staged database:
--   docker compose exec -T db psql -U parking -d parking -X -f - < scripts/measure_staging.sql
\pset border 1
\echo '== 1. Given MTM8 X/Y vs lon/lat reprojected to EPSG:32188 (live signs, metres)'
SELECT count(*) AS n, round(percentile_cont(0.5) WITHIN GROUP (ORDER BY d)::numeric, 3) AS p50,
       round(percentile_cont(0.99) WITHIN GROUP (ORDER BY d)::numeric, 3) AS p99, round(max(d)::numeric, 3) AS max
FROM (SELECT ST_Distance(geom_mtm8, ST_Transform(geom, 32188)) AS d FROM staging.sign WHERE description_rep = 'Réel') s;

\echo '== 2. Live sign poles: distance to the nearest Géobase centre line (metres)'
WITH p AS (SELECT DISTINCT ON (poteau_id_pot) poteau_id_pot, geom_mtm8 FROM staging.sign WHERE description_rep = 'Réel'),
n AS (SELECT (SELECT ST_Distance(p.geom_mtm8, s.geom_mtm8) FROM staging.street_segment s
              ORDER BY s.geom_mtm8 <-> p.geom_mtm8 LIMIT 1) AS d FROM p)
SELECT count(*) AS poles, round(percentile_cont(0.5) WITHIN GROUP (ORDER BY d)::numeric, 1) AS p50,
       round(percentile_cont(0.9) WITHIN GROUP (ORDER BY d)::numeric, 1) AS p90,
       round(percentile_cont(0.99) WITHIN GROUP (ORDER BY d)::numeric, 1) AS p99,
       count(*) FILTER (WHERE d <= 10) AS le10, count(*) FILTER (WHERE d <= 20) AS le20,
       count(*) FILTER (WHERE d <= 30) AS le30, count(*) FILTER (WHERE d > 50) AS gt50
FROM n;

\echo '== 3. Coverage per borough: live signs per km of curb (both sides of classes 0, 5, 6, 7)'
WITH sides AS (
  SELECT regexp_replace(arr_gch, '\s*-\s*', '-', 'g') AS b, ST_Length(geom_mtm8) AS l
  FROM staging.street_segment WHERE classe IN (0, 5, 6, 7)
  UNION ALL
  SELECT regexp_replace(arr_drt, '\s*-\s*', '-', 'g'), ST_Length(geom_mtm8)
  FROM staging.street_segment WHERE classe IN (0, 5, 6, 7)),
curb AS (SELECT b, sum(l) / 1000 AS km FROM sides WHERE b <> 'N/A' GROUP BY b),
sg AS (SELECT coalesce(regexp_replace(nom_arrond, '\s*-\s*', '-', 'g'), '(none)') AS b,
              count(*) FILTER (WHERE description_rep = 'Réel') AS live, count(*) AS all_rows,
              count(DISTINCT poteau_id_pot) FILTER (WHERE description_rep = 'Réel') AS poles,
              max(date_execution_act) FILTER (WHERE description_rep = 'Réel') AS last_action
       FROM staging.sign GROUP BY 1)
SELECT coalesce(c.b, sg.b) AS borough, coalesce(sg.live, 0) AS live_signs, coalesce(sg.poles, 0) AS live_poles,
       coalesce(sg.all_rows, 0) AS all_rows, round(c.km::numeric) AS curb_km,
       round((coalesce(sg.live, 0) / nullif(c.km, 0))::numeric, 1) AS signs_per_curb_km, sg.last_action
FROM curb c FULL JOIN sg ON sg.b = c.b ORDER BY 2 DESC;

\echo '== 4. Géobase segments with no borough on either side (other cities of the agglomeration)'
SELECT count(*) FILTER (WHERE arr_gch = 'N/A' AND arr_drt = 'N/A') AS outside_city, count(*) AS all_segments
FROM staging.street_segment;

\echo '== 5. Live signs by arrow code (FLECHE_PAN, undocumented)'
SELECT fleche_pan, count(*) FROM staging.sign WHERE description_rep = 'Réel' GROUP BY 1 ORDER BY 2 DESC;

\echo '== 6. Live signs per pole'
SELECT n AS signs_on_pole, count(*) AS poles FROM (
  SELECT count(*) AS n FROM staging.sign WHERE description_rep = 'Réel' GROUP BY poteau_id_pot) x
GROUP BY 1 ORDER BY 1 LIMIT 12;

\echo '== 7. Live sign poles missing from the pole file, and pole file poles carrying a live parking sign'
SELECT count(DISTINCT s.poteau_id_pot) FILTER (WHERE p.poteau_id_pot IS NULL) AS missing_in_pole_file,
       count(DISTINCT s.poteau_id_pot) AS live_sign_poles,
       (SELECT count(*) FROM staging.pole) AS pole_file_rows
FROM staging.sign s LEFT JOIN staging.pole p USING (poteau_id_pot) WHERE s.description_rep = 'Réel';

\echo '== 8. Paid places: distance to the nearest live sign pole (metres)'
WITH p AS (SELECT no_place, ST_Transform(geom, 32188) AS g FROM staging.paid_place),
n AS (SELECT (SELECT ST_Distance(p.g, s.geom_mtm8) FROM staging.sign s WHERE s.description_rep = 'Réel'
              ORDER BY s.geom_mtm8 <-> p.g LIMIT 1) AS d FROM p)
SELECT count(*) AS places, round(percentile_cont(0.5) WITHIN GROUP (ORDER BY d)::numeric, 1) AS p50,
       round(percentile_cont(0.9) WITHIN GROUP (ORDER BY d)::numeric, 1) AS p90 FROM n;

\echo '== 9. Last load'
SELECT r.id, r.status, r.started_at, f.source_key, f.row_count, f.encoding, f.portal_last_modified
FROM meta.load_run r JOIN meta.load_file f ON f.run_id = r.id
WHERE r.id = (SELECT max(id) FROM meta.load_run WHERE status = 'staged') ORDER BY f.source_key;

\echo '== 10. Live sign poles: Géobase segments within 15 m (more than one = near an intersection, ambiguous)'
WITH p AS (SELECT DISTINCT ON (poteau_id_pot) poteau_id_pot, geom_mtm8 FROM staging.sign WHERE description_rep = 'Réel')
SELECT least(n, 4) AS segments_within_15m, count(*) AS poles FROM (
  SELECT (SELECT count(*) FROM staging.street_segment s WHERE ST_DWithin(s.geom_mtm8, p.geom_mtm8, 15)) AS n FROM p) x
GROUP BY 1 ORDER BY 1;

\echo '== 11. Side of the nearest segment, relative to its digitising direction (live sign poles within 30 m)'
WITH p AS (SELECT DISTINCT ON (poteau_id_pot) poteau_id_pot, geom_mtm8 FROM staging.sign WHERE description_rep = 'Réel'),
n AS (SELECT p.geom_mtm8 AS g, (SELECT s.geom_mtm8 FROM staging.street_segment s
        WHERE ST_DWithin(s.geom_mtm8, p.geom_mtm8, 30) ORDER BY s.geom_mtm8 <-> p.geom_mtm8 LIMIT 1) AS seg FROM p),
side AS (SELECT CASE WHEN seg IS NULL THEN 'none within 30 m'
                     WHEN ST_LineLocatePoint(seg, g) IN (0, 1) THEN 'beyond an end'
                     -- sign of the 2D cross product between the segment direction and the point
                     WHEN (ST_X(ST_LineInterpolatePoint(seg, least(ST_LineLocatePoint(seg, g) + 0.001, 1))) - ST_X(ST_LineInterpolatePoint(seg, greatest(ST_LineLocatePoint(seg, g) - 0.001, 0))))
                        * (ST_Y(g) - ST_Y(ST_ClosestPoint(seg, g)))
                        - (ST_Y(ST_LineInterpolatePoint(seg, least(ST_LineLocatePoint(seg, g) + 0.001, 1))) - ST_Y(ST_LineInterpolatePoint(seg, greatest(ST_LineLocatePoint(seg, g) - 0.001, 0))))
                        * (ST_X(g) - ST_X(ST_ClosestPoint(seg, g))) > 0 THEN 'left' ELSE 'right' END AS side FROM n)
SELECT side, count(*) FROM side GROUP BY 1 ORDER BY 2 DESC;
