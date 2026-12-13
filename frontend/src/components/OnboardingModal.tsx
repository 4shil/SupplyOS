import { useEffect, useState } from 'react';
import { CheckCircle2, Sparkles, Upload } from 'lucide-react';
import { api } from '../api/client';
import { useSupplyStore } from '../store/supplyStore';

export function OnboardingModal() {
  const { showOnboarding, setShowOnboarding, bumpDataVersion, setActiveTab } = useSupplyStore();

  useEffect(() => {
    if (!showOnboarding) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setShowOnboarding(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [showOnboarding, setShowOnboarding]);

  const [step, setStep] = useState<'choose' | 'warehouse' | 'inventory' | 'done'>('choose');
  const [whName, setWhName] = useState('Main Store Warehouse');
  const [whCity, setWhCity] = useState('Mumbai');
  const [whCountry, setWhCountry] = useState('India');
  const [whCap, setWhCap] = useState(5000);
  const [createdWhId, setCreatedWhId] = useState<number | null>(null);

  const [firstProductName, setFirstProductName] = useState('');
  const [firstProductQty, setFirstProductQty] = useState(50);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  if (!showOnboarding) return null;

  const handleLoadDemo = async () => {
    setBusy(true);
    setNotice(null);
    try {
      await api.loadDemoMode(true);
      bumpDataVersion();
      setShowOnboarding(false);
      setActiveTab('overview');
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Failed to load demo data');
    } finally {
      setBusy(false);
    }
  };

  const handleStartFreshWarehouse = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      await api.freshStart();
      const wh = await api.onboardingCreateWarehouse({
        name: whName,
        city: whCity,
        country: whCountry,
        capacity_units: whCap,
      });
      setCreatedWhId(wh.id);
      setStep('inventory');
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Failed to create warehouse');
    } finally {
      setBusy(false);
    }
  };

  const handleAddFirstItem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!firstProductName.trim()) {
      setStep('done');
      return;
    }
    setBusy(true);
    setNotice(null);
    try {
      const sku = firstProductName
        .trim()
        .toUpperCase()
        .replace(/[^A-Z0-9]+/g, '-')
        .slice(0, 12);
      await api.createProduct({
        sku: sku || 'ITEM-001',
        name: firstProductName.trim(),
        category: 'consumer',
        warehouse_id: createdWhId ?? undefined,
        initial_quantity: firstProductQty,
        min_stock_threshold: Math.max(10, Math.round(firstProductQty * 0.25)),
        safety_stock: Math.max(5, Math.round(firstProductQty * 0.15)),
      });
      setStep('done');
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Could not add product');
    } finally {
      setBusy(false);
    }
  };

  const handleCsvImport = async (file: File) => {
    setBusy(true);
    setNotice(null);
    try {
      const res = await api.importInventoryCsv(file);
      setNotice(`Imported ${res.created} new product(s) and updated ${res.updated}.`);
      setStep('done');
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'CSV import failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="modal-backdrop">
      <div className="modal-card" style={{ width: 560 }}>
        <div className="section-header" style={{ marginBottom: 0 }}>
          <div>
            <h2 style={{ fontSize: 16 }}>Welcome to SupplyOS</h2>
            <small>Get your warehouse up and running in under a minute</small>
          </div>
          <button type="button" className="btn btn-sm" onClick={() => setShowOnboarding(false)}>
            Close
          </button>
        </div>

        {notice && <div className="notice-banner notice-warn">{notice}</div>}

        {step === 'choose' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div className="rack-item-card" style={{ borderColor: '#ffb43c66' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <strong>Try Demo Mode (Recommended for Exploring)</strong>
                <span className="badge badge-yellow">Demo Data</span>
              </div>
              <p style={{ margin: 0, fontSize: 12, color: '#9ab0bc', lineHeight: 1.5 }}>
                Instantly load 3 realistic warehouses, 50 products, 12 months of demand history, active shipments, and AI stock recommendations. Clearly labeled as demonstration data.
              </p>
              <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void handleLoadDemo()}>
                <Sparkles size={14} /> {busy ? 'Loading Demo Store...' : 'One-Click Demo Mode'}
              </button>
            </div>

            <div className="rack-item-card">
              <strong>Set Up Your Own Store or Warehouse</strong>
              <p style={{ margin: 0, fontSize: 12, color: '#9ab0bc', lineHeight: 1.5 }}>
                Start clean by naming your warehouse, importing a CSV spreadsheet or adding your first product, and tracking stock right away.
              </p>
              <button type="button" className="btn" onClick={() => setStep('warehouse')}>
                Start Guided Setup (3 Short Steps)
              </button>
            </div>
          </div>
        )}

        {step === 'warehouse' && (
          <form onSubmit={handleStartFreshWarehouse} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ fontSize: 12, color: '#ffb43c', fontWeight: 600 }}>Step 1 of 3 — Name your warehouse</div>
            <div className="form-grid">
              <label className="field field-full">
                Warehouse / Shop Name
                <input required value={whName} onChange={e => setWhName(e.target.value)} />
              </label>
              <label className="field">
                City
                <input required value={whCity} onChange={e => setWhCity(e.target.value)} />
              </label>
              <label className="field">
                Country
                <input required value={whCountry} onChange={e => setWhCountry(e.target.value)} />
              </label>
              <label className="field field-full">
                Storage Capacity (total units)
                <input type="number" min={100} value={whCap} onChange={e => setWhCap(Number(e.target.value))} />
              </label>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <button type="button" className="btn" onClick={() => setStep('choose')}>Back</button>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                {busy ? 'Creating...' : 'Next: Add Inventory'}
              </button>
            </div>
          </form>
        )}

        {step === 'inventory' && (
          <form onSubmit={handleAddFirstItem} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ fontSize: 12, color: '#ffb43c', fontWeight: 600 }}>Step 2 of 3 — Add or import your inventory</div>
            <div className="form-grid">
              <label className="field">
                First Product Name
                <input
                  value={firstProductName}
                  onChange={e => setFirstProductName(e.target.value)}
                  placeholder="e.g. Packaging Boxes 40x30"
                />
              </label>
              <label className="field">
                Starting Quantity
                <input
                  type="number"
                  min={0}
                  value={firstProductQty}
                  onChange={e => setFirstProductQty(Number(e.target.value))}
                />
              </label>
            </div>

            <div className="notice-banner" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10 }}>
              <span style={{ fontSize: 12 }}>Have a spreadsheet? Import a CSV file instead.</span>
              <label className="btn btn-sm" style={{ cursor: 'pointer' }}>
                <Upload size={13} /> Import Inventory CSV
                <input
                  type="file"
                  accept=".csv"
                  style={{ display: 'none' }}
                  onChange={e => {
                    const f = e.target.files?.[0];
                    if (f) void handleCsvImport(f);
                    e.target.value = '';
                  }}
                />
              </label>
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" className="btn" onClick={() => setStep('done')}>
                Skip for Now
              </button>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                {busy ? 'Saving...' : 'Save & Continue'}
              </button>
            </div>
          </form>
        )}

        {step === 'done' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12, alignItems: 'flex-start' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: '#4ade80', fontWeight: 650 }}>
              <CheckCircle2 size={18} />
              Step 3 of 3 — Your warehouse is ready!
            </div>
            <p style={{ margin: 0, fontSize: 13, color: '#9ab0bc', lineHeight: 1.5 }}>
              You can add products, record stock additions or removals, track orders, and explore your 3D warehouse anytime. AI recommendations automatically activate once products have 30+ days of demand history.
            </p>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => {
                bumpDataVersion();
                setShowOnboarding(false);
                setActiveTab('overview');
              }}
            >
              Start Operations
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
