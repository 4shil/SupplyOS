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

