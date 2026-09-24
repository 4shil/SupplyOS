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

export function InventoryPage() {
  const { dataVersion, bumpDataVersion, openQuickStock, openQuickOrder, setActiveTab } = useSupplyStore();

  const [subTab, setSubTab] = useState<'products' | 'orders' | 'drafts' | 'suppliers'>('products');
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [drafts, setDrafts] = useState<PurchaseOrderDraft[]>([]);
  const [movements, setMovements] = useState<StockMovement[]>([]);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [loading, setLoading] = useState(true);

  const [whFilter, setWhFilter] = useState<number | null>(null);
  const [statusFilter, setStatusFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [banner, setBanner] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);

  const [showAddProduct, setShowAddProduct] = useState(false);
  const [showExtra, setShowExtra] = useState(false);
  const [editing, setEditing] = useState<InventoryItem | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<InventoryItem | null>(null);
  const [confirmOrderDelivery, setConfirmOrderDelivery] = useState<Order | null>(null);

  const [form, setForm] = useState({
    name: '',
    sku: '',
    category: 'consumer',
    initial_quantity: 50,
    warehouse_id: 1,
    supplier_id: 1,
    unit_cost: 25,
    selling_price: 40,
    min_order_qty: 10,
    aisle: 'D',
    rack: 4,
    level: 1,
    bin: 2,
    min_stock_threshold: 25,
    safety_stock: 15,
  });

