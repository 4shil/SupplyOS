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

