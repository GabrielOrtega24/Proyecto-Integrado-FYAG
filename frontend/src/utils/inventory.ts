import type { InventoryItem } from "../types";

/**
 * El backend clasifica el stock (CRITICAL / LOW / OK) midiendo el disponible,
 * es decir físico menos comprometido. El cliente no reimplementa esa regla:
 * solo cae al cálculo local para los artículos del modo demostración, que no
 * pasan por la API y por lo tanto no traen `stockStatus`.
 */
export function isStockAlert(item: InventoryItem) {
  return item.stockStatus ? item.stockStatus !== "OK" : item.stock <= item.minimumStock;
}
