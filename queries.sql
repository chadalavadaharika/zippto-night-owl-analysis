-- Q1 Delivered orders
SELECT COUNT(*) AS delivered_orders FROM orders;

-- Q2 Net GMV by city
SELECT city,ROUND(SUM(net_gmv),2) AS net_gmv FROM orders WHERE since=1 GROUP BY city ORDER BY net_gmv DESC;

-- Q3 Night share
SELECT ROUND(100.0*SUM(band='night')/COUNT(*),4) AS night_pct FROM orders WHERE since=1;

-- Q4 AOV
SELECT band,ROUND(AVG(gmv),2) AS aov FROM orders WHERE since=1 GROUP BY band;

-- Q5 On time
SELECT band,ROUND(100.0*AVG(ontime),4) AS ontime_pct FROM orders WHERE since=1 GROUP BY band;

-- Q6 Margin per order
SELECT band,ROUND(AVG(margin),2) AS margin_per_order FROM orders WHERE since=1 GROUP BY band;

-- Q7 Worst city
SELECT city,ROUND(AVG(margin),2) AS margin_per_night_order FROM orders WHERE since=1 AND band='night' GROUP BY city ORDER BY AVG(margin) LIMIT 1;

-- Q8 Night repeat
WITH n AS (SELECT customer_id,COUNT(*) cnt FROM orders WHERE since=1 AND band='night' GROUP BY customer_id) SELECT ROUND(100.0*AVG(cnt>=2),4) AS repeat_pct FROM n;

-- Q9 Refund rate
SELECT band,ROUND(100.0*SUM(refund)/SUM(gmv),4) AS refund_pct FROM orders WHERE since=1 GROUP BY band;

-- Q10 Duplicates
SELECT rows AS duplicate_rows FROM quality WHERE issue='Duplicate IDs';

-- Q11 UTC raw rows
SELECT rows AS utc_rows FROM quality WHERE issue='UTC raw rows';

-- Q12 Experiment lift
WITH n AS (SELECT customer_id,COUNT(*) cnt FROM orders WHERE since=1 AND band='night' GROUP BY customer_id), g AS (SELECT a.experiment_group,1.0*SUM(COALESCE(n.cnt,0))/COUNT(*) rate FROM assignments a LEFT JOIN n ON a.customer_id=n.customer_id GROUP BY a.experiment_group) SELECT (SELECT rate FROM g WHERE experiment_group='free_delivery') free_rate,(SELECT rate FROM g WHERE experiment_group='control') control_rate,ROUND(100.0*((SELECT rate FROM g WHERE experiment_group='free_delivery')/(SELECT rate FROM g WHERE experiment_group='control')-1),4) lift_pct;
