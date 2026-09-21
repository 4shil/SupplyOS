import { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { InventoryItem, Warehouse } from '../api/types';
import { useSupplyStore } from '../store/supplyStore';

export function QuickActionModals() {
  const {
    quickStockModal,
    closeQuickStock,
    quickOrderModal,
    closeQuickOrder,
    bumpDataVersion,
    activeWarehouseId,
  } = useSupplyStore();

  const [items, setItems] = useState<InventoryItem[]>([]);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);

  // Stock modal state
  const [selectedItemId, setSelectedItemId] = useState<number>(0);
  const [stockQty, setStockQty] = useState<number>(20);
  const [stockNote, setStockNote] = useState<string>('');
  const [confirmStep, setConfirmStep] = useState(false);
  const [stockErr, setStockErr] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Order modal state
  const [orderDir, setOrderDir] = useState<'inbound' | 'outbound'>('inbound');
  const [orderWhId, setOrderWhId] = useState<number>(1);
  const [orderProdId, setOrderProdId] = useState<number>(0);
  const [orderQty, setOrderQty] = useState<number>(40);
  const [orderPartner, setOrderPartner] = useState<string>('');
  const [orderCity, setOrderCity] = useState<string>('Singapore');
  const [orderDate, setOrderDate] = useState<string>(new Date(Date.now() + 3 * 86400_000).toISOString().slice(0, 10));
  const [orderErr, setOrderErr] = useState<string | null>(null);

  useEffect(() => {
    if (!quickStockModal && !quickOrderModal) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        closeQuickStock();
        closeQuickOrder();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [quickStockModal, quickOrderModal, closeQuickStock, closeQuickOrder]);

  useEffect(() => {
    if (!quickStockModal && !quickOrderModal) return;
    void Promise.all([api.getInventory({}), api.getWarehouses()]).then(([inv, whs]) => {
      const validInv = inv.filter(i => i.product_id != null);
      setItems(validInv);
      setWarehouses(whs);

      if (quickStockModal) {
        const match = quickStockModal.productId
          ? validInv.find(
              i =>
                i.product_id === quickStockModal.productId &&
                (!quickStockModal.warehouseId || i.warehouse_id === quickStockModal.warehouseId),
            )
          : validInv[0];
        setSelectedItemId(match?.id ?? validInv[0]?.id ?? 0);
        setStockQty(15);
        setStockNote('');
        setConfirmStep(false);
        setStockErr(null);
      }

