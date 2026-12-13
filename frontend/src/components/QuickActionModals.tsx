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

      if (quickOrderModal) {
        setOrderErr(null);
        if ('mode' in quickOrderModal) {
          const defaultWh = activeWarehouseId ?? whs[0]?.id ?? 1;
          const firstItem = validInv.find(i => i.warehouse_id === defaultWh) ?? validInv[0];
          setOrderDir('inbound');
          setOrderWhId(defaultWh);
          setOrderProdId(firstItem?.product_id ?? 0);
          setOrderQty(40);
          setOrderPartner(firstItem?.supplier_name ?? 'Primary Supplier');
          setOrderCity(whs.find(w => w.id === defaultWh)?.city ?? 'Singapore');
        } else {
          setOrderDir(quickOrderModal.direction);
          setOrderWhId(quickOrderModal.warehouseId);
          setOrderProdId(quickOrderModal.productId);
          setOrderQty(Math.max(1, quickOrderModal.quantity));
          const matchItem = validInv.find(i => i.product_id === quickOrderModal.productId);
          setOrderPartner(quickOrderModal.supplierName ?? matchItem?.supplier_name ?? 'Primary Supplier');
          setOrderCity(whs.find(w => w.id === quickOrderModal.warehouseId)?.city ?? 'Singapore');
        }
      }
    });
  }, [quickStockModal, quickOrderModal, activeWarehouseId]);

  const currentStockItem = items.find(i => i.id === selectedItemId);
  const currentOrderItem = items.find(i => i.product_id === orderProdId);

  const handleConfirmStock = async () => {
    if (!quickStockModal || !currentStockItem?.product_id) return;
    if (stockQty <= 0) {
      setStockErr('Please enter a quantity greater than zero.');
      return;
    }
    setSubmitting(true);
    setStockErr(null);
    try {
      const delta = quickStockModal.mode === 'add' ? stockQty : -stockQty;
      await api.adjustStock(currentStockItem.product_id, {
        warehouse_id: currentStockItem.warehouse_id,
        delta,
        reference: quickStockModal.mode === 'add' ? 'QUICK-ADD' : 'QUICK-REMOVE',
        notes: stockNote.trim() || (quickStockModal.mode === 'add' ? 'Quick stock received' : 'Quick stock removed'),
      });
      bumpDataVersion();
      closeQuickStock();
    } catch (err) {
      setStockErr(err instanceof Error ? err.message : 'Could not update stock');
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirmOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!orderProdId || orderQty <= 0) {
      setOrderErr('Please select a product and enter a valid quantity.');
      return;
    }
    setSubmitting(true);
    setOrderErr(null);
    try {
      await api.createOrder({
        direction: orderDir,
        warehouse_id: orderWhId,
        counterpart_name: orderPartner.trim() || (orderDir === 'inbound' ? 'Supplier Restock' : 'Customer Delivery'),
        destination_city: orderCity.trim() || 'Local',
        destination_country: '',
        priority: 'normal',
        expected_date: orderDate,
        items: [{ product_id: orderProdId, quantity: Number(orderQty) }],
      });
      bumpDataVersion();
      closeQuickOrder();
    } catch (err) {
      setOrderErr(err instanceof Error ? err.message : 'Could not create order');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      {quickStockModal && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <div className="section-header" style={{ marginBottom: 0 }}>
              <h2>{quickStockModal.mode === 'add' ? 'Add Stock to Shelf' : 'Remove Stock from Shelf'}</h2>
              <button type="button" className="btn btn-sm" onClick={closeQuickStock}>
                Cancel
              </button>
            </div>

            {stockErr && <div className="notice-banner notice-error">{stockErr}</div>}

            {!confirmStep ? (
              <>
                <label className="field">
                  Choose Product
                  <select
                    value={selectedItemId}
                    onChange={e => setSelectedItemId(Number(e.target.value))}
                  >
                    {items.map(i => (
                      <option key={i.id} value={i.id}>
                        {i.product_name} ({i.warehouse_name} · Currently {i.quantity_on_hand})
                      </option>
                    ))}
                  </select>
                </label>
                <label className="field">
                  How many units to {quickStockModal.mode === 'add' ? 'add' : 'remove'}?
                  <input
                    type="number"
                    min={1}
                    value={stockQty}
                    onChange={e => setStockQty(Math.max(1, Number(e.target.value)))}
                  />
                </label>
                <label className="field">
                  Note (optional)
                  <input
                    value={stockNote}
                    onChange={e => setStockNote(e.target.value)}
                    placeholder={quickStockModal.mode === 'add' ? 'e.g. Morning delivery arrived' : 'e.g. Walk-in sale or damaged units'}
                  />
                </label>
                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                  <button type="button" className="btn btn-primary" onClick={() => setConfirmStep(true)}>
                    Review &amp; Confirm
                  </button>
                </div>
              </>
            ) : (
              <>
                <div className="notice-banner notice-warn">
                  <strong>Please confirm this inventory update:</strong>
                  <div style={{ marginTop: 6 }}>
                    {quickStockModal.mode === 'add' ? 'Add' : 'Remove'} <strong>{stockQty} units</strong> of{' '}
                    <strong>{currentStockItem?.product_name}</strong> at {currentStockItem?.warehouse_name}.
                  </div>
                  <div style={{ marginTop: 4, fontSize: 11 }}>
                    Stock will change from{' '}
                    <strong>{currentStockItem?.quantity_on_hand ?? 0}</strong> to{' '}
                    <strong>
                      {quickStockModal.mode === 'add'
                        ? (currentStockItem?.quantity_on_hand ?? 0) + stockQty
                        : Math.max(0, (currentStockItem?.quantity_on_hand ?? 0) - stockQty)}
                    </strong>{' '}
                    units.
                  </div>
                </div>
                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                  <button type="button" className="btn" onClick={() => setConfirmStep(false)}>
                    Back
                  </button>
                  <button type="button" className="btn btn-primary" disabled={submitting} onClick={() => void handleConfirmStock()}>
                    {submitting ? 'Saving...' : 'Confirm Update'}
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {quickOrderModal && (
        <div className="modal-backdrop">
          <form className="modal-card" onSubmit={handleConfirmOrder}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <h2>{'mode' in quickOrderModal ? 'Create New Order' : 'Confirm Suggested Restock Order'}</h2>
              <button type="button" className="btn btn-sm" onClick={closeQuickOrder}>
                Cancel
              </button>
            </div>

            {orderErr && <div className="notice-banner notice-error">{orderErr}</div>}

            <div className="form-grid">
              <label className="field">
                Order Type
                <select value={orderDir} onChange={e => setOrderDir(e.target.value as 'inbound' | 'outbound')}>
                  <option value="inbound">Order from Supplier (Incoming)</option>
                  <option value="outbound">Ship to Customer (Outgoing)</option>
                </select>
              </label>
              <label className="field">
                Warehouse
                <select value={orderWhId} onChange={e => setOrderWhId(Number(e.target.value))}>
                  {warehouses.map(w => (
                    <option key={w.id} value={w.id}>{w.name}</option>
                  ))}
                </select>
              </label>
              <label className="field field-full">
                Product
                <select value={orderProdId} onChange={e => setOrderProdId(Number(e.target.value))}>
                  {items.map(i => (
                    <option key={i.id} value={i.product_id ?? 0}>
                      {i.product_name} (Available: {i.available_quantity} @ {i.warehouse_name})
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                Quantity
                <input type="number" min={1} required value={orderQty} onChange={e => setOrderQty(Number(e.target.value))} />
              </label>
              <label className="field">
                Expected Arrival / Delivery
                <input type="date" required value={orderDate} onChange={e => setOrderDate(e.target.value)} />
              </label>
              <label className="field">
                {orderDir === 'inbound' ? 'Supplier Name' : 'Customer Name'}
                <input required value={orderPartner} onChange={e => setOrderPartner(e.target.value)} />
              </label>
              <label className="field">
                City
                <input required value={orderCity} onChange={e => setOrderCity(e.target.value)} />
              </label>
            </div>

            <div className="notice-banner">
              <strong>Summary:</strong> {orderDir === 'inbound' ? 'Order' : 'Ship'}{' '}
              <strong>{orderQty} units</strong> of <strong>{currentOrderItem?.product_name ?? 'selected item'}</strong>.
              Stock levels update automatically when marked delivered.
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" className="btn" onClick={closeQuickOrder}>
                Cancel
              </button>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? 'Creating...' : 'Confirm & Create Order'}
              </button>
            </div>
          </form>
        </div>
      )}
    </>
  );
}
