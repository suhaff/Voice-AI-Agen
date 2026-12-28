-- Tomorrow's schedule by technician (the latest date that was planned).
SELECT t.name AS technician,
       s.slot,
       c.name AS customer,
       COALESCE(v.appliance, w.appliance) AS appliance,
       COALESCE(v.id, w.id) AS case_id,
       s.reason
FROM repair.schedule s
JOIN repair.technicians t ON t.id = s.technician_id
LEFT JOIN repair.visits v ON v.id = s.visit_id
LEFT JOIN repair.waiting_list w ON w.id = s.waiting_id
JOIN repair.customers c ON c.id = COALESCE(v.customer_id, w.customer_id)
WHERE s.visit_date = (SELECT max(visit_date) FROM repair.schedule)
ORDER BY t.name, s.slot;
