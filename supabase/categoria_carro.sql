-- Run this in the Supabase SQL editor.
-- Unifica la categoría "Transporte" en "Carro" (el nombre que ya usaban los
-- formularios de gastos y MSI). Presupuestos, suscripciones y OCR guardaban
-- "Transporte", así que esos gastos no cuadraban con su presupuesto.

BEGIN;

UPDATE expenses          SET category = 'Carro' WHERE category = 'Transporte';
UPDATE subscriptions     SET category = 'Carro' WHERE category = 'Transporte';
UPDATE installment_plans SET category = 'Carro' WHERE category = 'Transporte';

-- budgets tiene UNIQUE (user_id, category, period). Si en un periodo ya
-- existe presupuesto de "Carro", se conserva ese y se borra el de "Transporte".
DELETE FROM budgets t
USING budgets c
WHERE t.category = 'Transporte'
  AND c.category = 'Carro'
  AND c.user_id  = t.user_id
  AND c.period   = t.period;

UPDATE budgets SET category = 'Carro' WHERE category = 'Transporte';

COMMIT;
