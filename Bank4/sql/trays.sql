-- Each snapshot has a unique cutoff and immutable source hash. UTC only.
create or replace view customers_tray as
 select c.customer_id,b.as_of,b.version,b.loaded_at,c.branch_id,c.account_status
 from customers c cross join batch b where c.account_status='ACTIVE';
create or replace view usage_tray as
 select p.customer_id,b.as_of,b.version,b.loaded_at,
 coalesce(sum(quantity) filter(where purchased_at >= as_of-interval '1 month'),0) actions_last_month,
 coalesce(sum(quantity) filter(where purchased_at >= as_of-interval '2 months' and purchased_at<as_of-interval '1 month'),0) actions_prev_month,
 floor(extract(epoch from as_of-max(purchased_at))/86400)::integer days_since_last_action
 from purchases p join batch b on p.purchased_at<b.as_of and p.recorded_at<b.as_of
 where purchase_kind='SERVICE_UNIT' and status='COMPLETED' group by 1,2,3,4;
create or replace view billing_tray as
 select h.customer_id,b.as_of,b.version,b.loaded_at,
 sum(total_charge_ils) filter(where period_end=as_of) charges_last_month_ils,
 sum(total_charge_ils) filter(where period_end=as_of-interval '1 month') charges_prev_month_ils,
 count(*) bill_count
 from billing_history h join batch b on h.calculated_at<=b.as_of and period_end<=as_of
 and period_start>=as_of-interval '2 months' group by 1,2,3,4;
create or replace view assignments_tray as
 select a.customer_id,b.as_of,b.version,b.loaded_at,count(*) products,
 string_agg(a.assignment_id||':'||a.plan_id,',' order by product_id) active_plans
 from customer_products a join batch b on a.effective_from<=as_of and (effective_to is null or as_of<effective_to)
 and a.recorded_at<=as_of group by 1,2,3,4;
create or replace view service_tray as
 select c.customer_id, c.as_of,c.version,c.loaded_at,count(s.service_case_id) open_service_cases_at_cutoff
 from customers_tray c left join service_cases s on s.customer_id=c.customer_id and s.opened_at<c.as_of
 and (s.resolved_at is null or s.resolved_at>=c.as_of) group by 1,2,3,4;
create or replace view risk_tray as
 select r.*,b.version,b.loaded_at from risk_scores r join batch b using(as_of);
grant select on customers_tray,usage_tray,billing_tray,assignments_tray,service_tray,risk_tray to graphreader;
