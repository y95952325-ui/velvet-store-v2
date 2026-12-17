-- NEXUS Premium Store Pro
-- أسعار استرشادية بالجنيه المصري. خذ نسخة احتياطية من store.db قبل التنفيذ.
-- نفّذ هذا الملف على قاعدة بياناتك الحالية لتحديث المنتجات فقط دون حذف الطلبات أو العملاء.
BEGIN TRANSACTION;
UPDATE products SET price = CASE id
  WHEN 8 THEN 44999
  WHEN 9 THEN 49999
  WHEN 10 THEN 59999
  WHEN 11 THEN 64999
  WHEN 12 THEN 74999
  WHEN 13 THEN 89999
  WHEN 14 THEN 109999
  WHEN 15 THEN 99999
  WHEN 16 THEN 119999
  WHEN 17 THEN 77500
  WHEN 18 THEN 109999
  WHEN 19 THEN 104999
  WHEN 20 THEN 99999
  WHEN 21 THEN 89999
  WHEN 22 THEN 84999
  WHEN 23 THEN 79999
  WHEN 24 THEN 74999
  WHEN 25 THEN 69999
  WHEN 26 THEN 64999
  WHEN 27 THEN 59999
  WHEN 28 THEN 39999
  WHEN 29 THEN 42999
  WHEN 30 THEN 49999
  WHEN 31 THEN 54999
  WHEN 32 THEN 59999
  WHEN 33 THEN 64999
  WHEN 34 THEN 69999
  WHEN 35 THEN 74999
  WHEN 36 THEN 79999
  WHEN 37 THEN 84999
  WHEN 39 THEN 49999
  WHEN 40 THEN 52999
  WHEN 41 THEN 55999
  WHEN 42 THEN 58999
  WHEN 43 THEN 61999
  WHEN 44 THEN 64999
  WHEN 45 THEN 67999
  WHEN 46 THEN 70999
  WHEN 47 THEN 73999
  WHEN 48 THEN 249999
  WHEN 49 THEN 279999
  WHEN 50 THEN 179999
  WHEN 51 THEN 74999
  WHEN 52 THEN 68999
  ELSE price END
WHERE id IN (8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,39,40,41,42,43,44,45,46,47,48,49,50,51,52);
UPDATE products SET name='MacBook Pro 13" M1 Chip', short_specs='M1 Chip • 16GB RAM • 512GB SSD' WHERE id=8;
UPDATE products SET name='MacBook Pro 14" M1 Pro Chip', short_specs='M1 Pro • 16GB RAM • 512GB SSD' WHERE id=9;
UPDATE products SET name='MacBook Pro 16" M1 Pro Chip', short_specs='M1 Pro • 16GB RAM • 512GB SSD' WHERE id=10;
UPDATE products SET name='MacBook Pro 14" M2 Pro Chip', short_specs='M2 Pro • 16GB RAM • 512GB SSD' WHERE id=11;
UPDATE products SET name='MacBook Pro 16" M2 Pro Chip', short_specs='M2 Pro • 16GB RAM • 512GB SSD' WHERE id=12;
UPDATE products SET name='MacBook Pro 14" M3 Pro Chip', short_specs='M3 Pro • 18GB RAM • 512GB SSD' WHERE id=13;
UPDATE products SET name='MacBook Pro 16" M3 Pro Chip', short_specs='M3 Pro • 18GB RAM • 512GB SSD' WHERE id=14;
UPDATE products SET name='MacBook Pro 14" M3 Chip', short_specs='M3 Chip • 16GB RAM • 512GB SSD' WHERE id=15;
UPDATE products SET name='MacBook Pro 16" M3 Pro Chip', short_specs='M3 Pro • 18GB RAM • 512GB SSD' WHERE id=16;
UPDATE products SET name='MacBook Pro 14" M4 Chip', short_specs='M4 Chip • 16GB RAM • 512GB SSD' WHERE id=17;
COMMIT;
