import { useEffect, useState } from 'react';
import { ChevronDown, ChevronUp, Download, Minus, Plus, Upload } from 'lucide-react';
import { api } from '../api/client';
import type { InventoryItem, Order, PurchaseOrderDraft, StockMovement, Supplier, Warehouse } from '../api/types';
import { useSupplyStore } from '../store/supplyStore';

const PLAIN_STATUS: Record<string, string> = {
  green: 'Healthy',
  yellow: 'Low Soon',
  red: 'Running Out',
  blue: 'Overstocked',
  grey: 'Empty Shelf',
};

const ORDER_BADGE: Record<string, { text: string; cls: string }> = {
  pending: { text: 'Waiting', cls: 'badge-yellow' },
  confirmed: { text: 'Confirmed', cls: 'badge-blue' },
  in_transit: { text: 'On the Way', cls: 'badge-yellow' },
  delivered: { text: 'Delivered', cls: 'badge-green' },
  cancelled: { text: 'Cancelled', cls: 'badge-grey' },
};

