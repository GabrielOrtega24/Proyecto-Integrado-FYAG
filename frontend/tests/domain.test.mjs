import test from 'node:test';
import assert from 'node:assert/strict';
import { roles, allowed, home, rows, stock, criticalItems, makeAlerts, visibleWorks, transitions, totals, level, spent, money } from '../src/domain/model.mjs';
test('Inicio válido para cada perfil', () => Object.keys(roles).forEach(r => assert.ok(allowed(r, home(r)))));
test('Finanzas no accede a hojas ni bitácora', () => ['hojas', 'bitacora'].forEach(k => assert.equal(allowed('F', k), false)));
test('Consulta ve trazas, no mantiene usuarios', () => {
  assert.ok(allowed('C', 'bitacora'));
  assert.ok(!allowed('C', 'usuarios'));
});
test('Solo Finanzas y Administración reciben requerimientos', () => assert.deepEqual(Object.keys(roles).filter(r => allowed(r, 'solicitudes')), ['A', 'F']));
test('Técnica ve sus asignaciones y Bodega solo obras en proceso', () => {
  assert.ok(visibleWorks('T', rows).every(x => x.tech === 'Camila Soto'));
  assert.ok(visibleWorks('B', rows).every(x => x.status === 'En proceso'));
});
test('Transiciones restringidas por actor y origen', () => {
  assert.deepEqual(transitions('Finalizada', 'S'), []);
  assert.deepEqual(transitions('Cancelada', 'A'), ['En proceso']);
  assert.ok(!transitions('Suspendida', 'A').includes('Finalizada'));
  assert.deepEqual(transitions('En proceso', 'C'), []);
});
test('Disponibilidad al límite con stock físico superior al mínimo', () => {
  assert.equal(criticalItems(stock).length, 2);
  assert.equal(criticalItems([stock[0]])[0][0], 'REF-014');
  assert.equal(makeAlerts(stock.slice(2)).length, 2);
});
test('Sin presupuesto o sin permiso no implica cero', () => {
  assert.equal(spent(20, 0), '—');
  assert.equal(money(null), '—');
  assert.equal(money(0), '$0');
});
test('Límites del semáforo sin redondeo previo', () => assert.deepEqual([79.999, 80, 100, 100.001].map(n => level(n, 100)), ['green', 'amber', 'amber', 'red']));
test('Ejemplo de descuentos sucesivos del diagnóstico', () => assert.equal(totals(1, 100000, [10, 5, 2, 0, 0]).net, 83790));
