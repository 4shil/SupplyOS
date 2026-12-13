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

  const loadData = async () => {
    setLoading(true);
    try {
      const [inv, ords, drfs, mvs, whs, sups] = await Promise.all([
        api.getInventory({ warehouseId: whFilter, statusColor: statusFilter, search }),
        api.getOrders({ warehouseId: whFilter }),
        api.getPoDrafts(),
        api.getMovements(whFilter),
        api.getWarehouses(),
        api.getSuppliers(),
      ]);
      setItems(inv.filter(i => i.product_id != null));
      setOrders(ords);
      setDrafts(drfs);
      setMovements(mvs);
      setWarehouses(whs);
      setSuppliers(sups);
    } catch (err) {
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Failed to load inventory' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [whFilter, statusFilter, search, dataVersion]);

  const handleSaveProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      if (editing?.product_id) {
        await api.updateProduct(editing.product_id, {
          name: form.name,
          category: form.category,
          unit_cost: form.unit_cost,
          selling_price: form.selling_price,
          min_order_qty: form.min_order_qty,
          min_stock_threshold: form.min_stock_threshold,
          safety_stock: form.safety_stock,
          supplier_id: form.supplier_id,
        });
        setEditing(null);
        setBanner({ kind: 'ok', text: `Updated "${form.name}".` });
      } else {
        const autoSku = form.sku.trim() || `${form.category.slice(0, 3).toUpperCase()}-${Math.floor(100 + Math.random() * 899)}`;
        await api.createProduct({ ...form, sku: autoSku });
        setShowAddProduct(false);
        setBanner({ kind: 'ok', text: `Added "${form.name}".` });
      }
      bumpDataVersion();
    } catch (err) {
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Save failed' });
    }
  };

  return (
    <div className="page-scroll">
      {banner && <div className={`notice-banner ${banner.kind === 'ok' ? 'notice-ok' : 'notice-error'}`}>{banner.text}</div>}

      <div className="panel" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button type="button" className={`btn btn-sm ${subTab === 'products' ? 'btn-primary' : ''}`} onClick={() => setSubTab('products')}>
            Products ({items.length})
          </button>
          <button type="button" className={`btn btn-sm ${subTab === 'orders' ? 'btn-primary' : ''}`} onClick={() => setSubTab('orders')}>
            Orders &amp; Cargo ({orders.length})
          </button>
          <button type="button" className={`btn btn-sm ${subTab === 'drafts' ? 'btn-primary' : ''}`} onClick={() => setSubTab('drafts')}>
            AI PO Drafts ({drafts.filter(d => d.status === 'pending_approval').length})
          </button>
          <button type="button" className={`btn btn-sm ${subTab === 'suppliers' ? 'btn-primary' : ''}`} onClick={() => setSubTab('suppliers')}>
            Suppliers &amp; History
          </button>
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <a className="btn btn-sm" href="/api/inventory/export.csv" download="supplyos_inventory.csv">
            <Download size={13} /> Export CSV
          </a>
          <label className="btn btn-sm" style={{ cursor: 'pointer' }}>
            <Upload size={13} /> Import CSV
            <input
              type="file"
              accept=".csv"
              style={{ display: 'none' }}
              onChange={async e => {
                const f = e.target.files?.[0];
                if (f) {
                  try {
                    const res = await api.importInventoryCsv(f);
                    setBanner({ kind: 'ok', text: `Imported CSV: ${res.created} added, ${res.updated} updated.` });
                    bumpDataVersion();
                  } catch (err) {
                    setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Import failed' });
                  }
                }
                e.target.value = '';
              }}
            />
          </label>
          {subTab === 'orders' ? (
            <button type="button" className="btn btn-sm btn-primary" onClick={() => openQuickOrder()}>
              <Plus size={13} /> New Order
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-sm btn-primary"
              onClick={() => {
                setForm(f => ({ ...f, name: '', sku: '', warehouse_id: warehouses[0]?.id ?? 1, supplier_id: suppliers[0]?.id ?? 1 }));
                setShowExtra(false);
                setShowAddProduct(true);
              }}
            >
              <Plus size={13} /> New Product
            </button>
          )}
        </div>
      </div>

      {subTab === 'products' && (
        <>
          <div className="panel" style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
            <input
              type="search"
              placeholder="Search product name or code..."
              value={search}
              onChange={e => setSearch(e.target.value)}
              style={{ minWidth: 280, flex: '1 1 320px' }}
            />
            <select value={whFilter ?? ''} onChange={e => setWhFilter(e.target.value ? Number(e.target.value) : null)}>
              <option value="">All Locations</option>
              {warehouses.map(w => (
                <option key={w.id} value={w.id}>{w.name}</option>
              ))}
            </select>
            <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)}>
              <option value="all">All Stock Levels</option>
              <option value="red">Running Out</option>
              <option value="yellow">Low Soon</option>
              <option value="green">Healthy</option>
              <option value="blue">Overstocked</option>
            </select>
          </div>

          <div className="panel table-wrap">
            <table>
              <thead>
                <tr><th>Product</th><th>Location &amp; Shelf</th><th>Available</th><th>Supplier</th><th>Status</th><th>Quick Update</th></tr>
              </thead>
              <tbody>
                {loading && items.length === 0 ? (
                  <tr><td colSpan={6} className="empty-state">Loading products...</td></tr>
                ) : items.length === 0 ? (
                  <tr><td colSpan={6} className="empty-state">No products match your search.</td></tr>
                ) : (
                  items.map(item => (
                    <tr key={item.id}>
                      <td>
                        <strong>{item.product_name}</strong>
                        <div style={{ fontSize: 11, color: '#8fa2ad' }}>{item.sku} · {item.category}</div>
                      </td>
                      <td>{item.warehouse_name}<div style={{ fontSize: 11, color: '#8fa2ad' }}>Aisle {item.aisle}, Shelf {item.rack}</div></td>
                      <td><strong>{item.available_quantity}</strong> {item.unit}s</td>
                      <td>{item.supplier_name ?? 'Default'} ({item.supplier_lead_time_days ?? 7}d)</td>
                      <td><span className={`badge badge-${item.status_color}`}>{PLAIN_STATUS[item.status_color]}</span></td>
                      <td>
                        <div style={{ display: 'flex', gap: 6 }}>
                          <button type="button" className="btn btn-sm btn-primary" onClick={() => openQuickStock('add', item.product_id ?? undefined, item.warehouse_id)}>
                            <Plus size={12} /> Add
                          </button>
                          <button type="button" className="btn btn-sm" onClick={() => openQuickStock('remove', item.product_id ?? undefined, item.warehouse_id)}>
                            <Minus size={12} /> Remove
                          </button>
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={() => {
                              setForm(f => ({
                                ...f,
                                name: item.product_name ?? '',
                                sku: item.sku ?? '',
                                category: item.category ?? 'consumer',
                                unit_cost: item.unit_cost ?? f.unit_cost,
                                selling_price: item.selling_price ?? f.selling_price,
                                min_order_qty: item.min_order_qty ?? f.min_order_qty,
                                min_stock_threshold: item.min_stock_threshold ?? 25,
                                safety_stock: item.safety_stock ?? 15,
                                supplier_id: item.supplier_id ?? (suppliers[0]?.id ?? 1),
                              }));
                              setEditing(item);
                            }}
                          >
                            Edit
                          </button>
                          <button type="button" className="btn btn-sm btn-danger" onClick={() => setConfirmDelete(item)}>
                            Delete
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </>
      )}

      {subTab === 'orders' && (
        <div className="panel table-wrap">
          <table>
            <thead>
              <tr><th>Order &amp; Partner</th><th>Cargo &amp; Weight</th><th>Location</th><th>Expected</th><th>Status</th><th>Action</th></tr>
            </thead>
            <tbody>
              {orders.map(o => {
                const st = ORDER_BADGE[o.status] ?? { text: o.status, cls: 'badge-grey' };
                return (
                  <tr key={o.id}>
                    <td>
                      <span className={`badge ${o.direction === 'inbound' ? 'badge-blue' : 'badge-yellow'}`}>{o.direction}</span>{' '}
                      <strong>{o.counterpart_name}</strong>
                      <div style={{ fontSize: 11, color: '#8fa2ad' }}>{o.order_number} · {o.destination_city}</div>
                    </td>
                    <td>
                      <strong>{o.shipment?.total_cargo_qty ?? 0} units</strong> ({o.shipment?.total_weight_kg ?? 0} kg)
                      <div style={{ fontSize: 11, color: '#8fa2ad' }}>{o.items.map(i => `${i.product_name} ×${i.quantity}`).join(', ')}</div>
                    </td>
                    <td>{o.warehouse_name}</td>
                    <td style={{ whiteSpace: 'nowrap' }}>{o.expected_date}</td>
                    <td><span className={`badge ${st.cls}`}>{st.text}</span></td>
                    <td>
                      {o.status !== 'delivered' && o.status !== 'cancelled' ? (
                        <button type="button" className="btn btn-sm btn-primary" onClick={() => setConfirmOrderDelivery(o)}>
                          {o.direction === 'inbound' ? 'Mark Received' : 'Mark Delivered'}
                        </button>
                      ) : (
                        <span style={{ fontSize: 11, color: '#8fa2ad' }}>Completed</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {subTab === 'drafts' && (
        <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div className="section-header" style={{ marginBottom: 0 }}>
            <div>
              <h2>Purchase Order Drafts (Prepared by SupplyBrain &amp; SupplyFlow)</h2>
              <small>Approve drafts in Automations → Pending Approvals or Overview to commit budget and create inbound orders</small>
            </div>
            <button type="button" className="btn btn-sm btn-primary" onClick={() => setActiveTab('automations')}>
              Go to Approvals
            </button>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Draft #</th><th>Product</th><th>Warehouse</th><th>Qty</th><th>Total Cost</th><th>Status</th><th>Reason</th></tr>
              </thead>
              <tbody>
                {drafts.length === 0 ? (
                  <tr><td colSpan={7} className="empty-state">No PO drafts staged yet.</td></tr>
                ) : (
                  drafts.map(d => (
                    <tr key={d.id}>
                      <td><strong>{d.draft_number}</strong></td>
                      <td>{d.sku} · {d.product_name}</td>
                      <td>{d.warehouse_name}</td>
                      <td>{d.quantity}</td>
                      <td>₹{d.total_cost.toLocaleString()}</td>
                      <td><span className={`badge ${d.status === 'pending_approval' ? 'badge-yellow' : d.status === 'approved' ? 'badge-green' : 'badge-grey'}`}>{d.status.replace('_', ' ')}</span></td>
                      <td style={{ fontSize: 11, color: '#8fa2ad' }}>{d.reason}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subTab === 'suppliers' && (
        <div className="grid-2">
          <div className="panel table-wrap">
            <div className="section-header"><h2>Suppliers</h2></div>
            <table>
              <thead><tr><th>Supplier</th><th>Country</th><th>Lead Time</th><th>Reliability</th></tr></thead>
              <tbody>
                {suppliers.map(s => (
                  <tr key={s.id}>
                    <td><strong>{s.name}</strong><div style={{ fontSize: 11, color: '#8fa2ad' }}>{s.contact_email}</div></td>
                    <td>{s.country}</td>
                    <td>{s.lead_time_days} days</td>
                    <td>{s.reliability_score}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="panel table-wrap">
            <div className="section-header"><h2>Recent Stock Movements</h2></div>
            <table>
              <thead><tr><th>Product</th><th>Location</th><th>Change</th><th>Reference</th></tr></thead>
              <tbody>
                {movements.slice(0, 20).map(m => (
                  <tr key={m.id}>
                    <td><strong>{m.product_name}</strong></td>
                    <td>{m.warehouse_name}</td>
                    <td style={{ color: m.quantity_delta >= 0 ? '#4ade80' : '#f87171', fontWeight: 650 }}>
                      {m.quantity_delta >= 0 ? `+${m.quantity_delta}` : m.quantity_delta}
                    </td>
                    <td style={{ fontSize: 11, color: '#8fa2ad' }}>{m.reference}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {(showAddProduct || editing) && (
        <div className="modal-backdrop">
          <form className="modal-card" onSubmit={handleSaveProduct}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <h2>{editing ? `Edit ${editing.product_name}` : 'Add Product'}</h2>
              <button type="button" className="btn btn-sm" onClick={() => { setShowAddProduct(false); setEditing(null); }}>Cancel</button>
            </div>
            <div className="form-grid">
              <label className="field field-full">Product Name<input required value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} /></label>
              <label className="field">Category<select value={form.category} onChange={e => setForm({ ...form, category: e.target.value })}><option value="electronics">Electronics</option><option value="industrial">Industrial</option><option value="appliances">Appliances</option><option value="consumer">Consumer</option><option value="cold_chain">Cold Chain</option></select></label>
              <label className="field">Supplier<select value={form.supplier_id} onChange={e => setForm({ ...form, supplier_id: Number(e.target.value) })}>{suppliers.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
              <label className="field">Purchase Price (₹)<input type="number" step="0.5" min={0} value={form.unit_cost} onChange={e => setForm({ ...form, unit_cost: Number(e.target.value) })} /></label>
              <label className="field">Selling Price (₹)<input type="number" step="0.5" min={0} value={form.selling_price} onChange={e => setForm({ ...form, selling_price: Number(e.target.value) })} /></label>
              {!editing && (
                <>
                  <label className="field">Starting Stock<input type="number" min={0} value={form.initial_quantity} onChange={e => setForm({ ...form, initial_quantity: Number(e.target.value) })} /></label>
                  <label className="field">Warehouse<select value={form.warehouse_id} onChange={e => setForm({ ...form, warehouse_id: Number(e.target.value) })}>{warehouses.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}</select></label>
                </>
              )}
            </div>
            <button type="button" style={{ background: 'transparent', border: 0, padding: 0, color: '#ffb43c', fontSize: 12, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 4, width: 'fit-content' }} onClick={() => setShowExtra(v => !v)}>
              {showExtra ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
              {showExtra ? 'Hide shelf & threshold options' : 'Optional shelf & threshold settings'}
            </button>
            {showExtra && (
              <div className="form-grid">
                <label className="field">Min Order Qty (MOQ)<input type="number" min={1} value={form.min_order_qty} onChange={e => setForm({ ...form, min_order_qty: Number(e.target.value) })} /></label>
                <label className="field">Low Stock Threshold<input type="number" min={0} value={form.min_stock_threshold} onChange={e => setForm({ ...form, min_stock_threshold: Number(e.target.value) })} /></label>
              </div>
            )}
            <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <button type="submit" className="btn btn-primary">{editing ? 'Save Changes' : 'Create Product'}</button>
            </div>
          </form>
        </div>
      )}

      {confirmDelete && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <div className="section-header" style={{ marginBottom: 0 }}><h2>Confirm Deletion</h2><button type="button" className="btn btn-sm" onClick={() => setConfirmDelete(null)}>Cancel</button></div>
            <div className="notice-banner notice-error">Remove or archive <strong>{confirmDelete.product_name}</strong> ({confirmDelete.sku})? Historical orders and financial records are preserved automatically.</div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" className="btn" onClick={() => setConfirmDelete(null)}>Cancel</button>
              <button
                type="button"
                className="btn btn-danger"
                onClick={async () => {
                  if (confirmDelete.product_id) {
                    const res = await api.deleteProduct(confirmDelete.product_id);
                    setConfirmDelete(null);
                    setBanner({
                      kind: 'ok',
                      text: res.archived
                        ? `Archived "${confirmDelete.product_name}" (preserved historical orders & financial ledger).`
                        : `Deleted "${confirmDelete.product_name}".`,
                    });
                    bumpDataVersion();
                  }
                }}
              >
                Confirm
              </button>
            </div>
          </div>
        </div>
      )}

      {confirmOrderDelivery && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <div className="section-header" style={{ marginBottom: 0 }}><h2>Confirm Delivery</h2><button type="button" className="btn btn-sm" onClick={() => setConfirmOrderDelivery(null)}>Cancel</button></div>
            <div className="notice-banner notice-warn">Mark {confirmOrderDelivery.order_number} as delivered? Stock and SupplyFinance ledger will update transactionally.</div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" className="btn" onClick={() => setConfirmOrderDelivery(null)}>Cancel</button>
              <button type="button" className="btn btn-primary" onClick={async () => { await api.updateOrderStatus(confirmOrderDelivery.id, 'delivered'); setConfirmOrderDelivery(null); bumpDataVersion(); }}>Confirm</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
