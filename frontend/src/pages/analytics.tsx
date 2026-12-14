import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ArrowUpRight, CircleDollarSign, Download, Search, Star, Tag, Users, Wallet } from "lucide-react";
import { API, datasetLabel, useApi, type Datum, type Paged, type Row } from "../api";
import { Bars, Metric, Pager, Panel, Points, Query, Table, Title, money, num, percent } from "../components";

const source = "shopping_snapshot";
type Overview = {
  revenue: number; customers: number; average_spend: number; average_rating: number | null;
  rated_records: number; subscription_rate: number; discount_rate: number;
  categories: Datum[]; seasons: Datum[]; products: Datum[];
};
type Recommendation = { title: string; evidence: string; action: string; limitations: string; dataset_id: string; priority: string };

export function Executive() {
  const overview = useApi<Overview>("/analytics/overview");
  const recommendations = useApi<Recommendation[]>("/recommendations");
  return <>
    <Title title="Executive dashboard" subtitle="Revenue, shopper behavior, and product performance at a glance." dataset={source} />
    <Query result={overview}>{data =>
      <>
        <div className="metrics-grid">
          <Metric label="Recorded revenue" value={money(data.revenue)} icon={<CircleDollarSign size={17} />} note="Observed purchase value" />
          <Metric label="Total customers" value={num(data.customers)} icon={<Users size={17} />} note="Unique snapshot customers" />
          <Metric label="Average purchase" value={money(data.average_spend, "USD", 2)} icon={<Wallet size={17} />} note="Per recorded purchase" />
          <Metric label="Average rating" value={data.average_rating?.toFixed(2) ?? "—"} icon={<Star size={17} />} note={`Out of 5 · ${num(data.rated_records)} ratings`} />
        </div>
        <div className="dashboard-grid">
          <Panel title="Revenue by category" subtitle="Recorded purchase value across merchandise categories">
            <Bars data={data.categories} format={value => value === 0 ? "$0" : `$${num(Math.round(value / 1000))}k`} />
          </Panel>
          <Panel title="Shopper activity" subtitle="Share of snapshot customers">
            <div className="rates">
              <Rate label="Subscribed" value={data.subscription_rate} icon={<Users size={19} />} />
              <Rate label="Used a discount" value={data.discount_rate} icon={<Tag size={19} />} />
            </div>
            <Link className="text-link" to="/customers">Explore customers <ArrowRight size={15} /></Link>
          </Panel>
        </div>
        <div className="dashboard-grid secondary-grid">
          <Panel title="Top products by revenue" subtitle="Ranked by recorded sales" action={<ArrowUpRight size={18} className="subtle-icon" />}>
            <Table rows={data.products.slice(0, 5)} columns={[
              { key: "name", label: "Product" },
              { key: "customers", label: "Purchases", render: v => num(Number(v)) },
              { key: "revenue", label: "Revenue", render: v => money(Number(v)) },
            ]} />
          </Panel>
          <Panel title="Revenue by season" subtitle="Purchase values grouped by seasonal label">
            <Bars data={["Spring", "Summer", "Fall", "Winter"].map(name => data.seasons.find(row => row.name === name)).filter((row): row is Datum => Boolean(row))}
              format={value => value === 0 ? "$0" : `$${num(Math.round(value / 1000))}k`} />
          </Panel>
        </div>
      </>
    }</Query>
    <Panel title="Recommended actions" subtitle="Rules based on observed metrics and trained model outputs">
      <Query result={recommendations}>{items => items.length ? <div className="recommendations">
        {items.map(item => <details key={item.title}>
          <summary><span>{item.title}</span><span className="tag">{datasetLabel[item.dataset_id]}</span></summary>
          <p>{item.evidence} {item.action}</p><small>{item.priority} priority · {item.limitations}</small>
        </details>)}
      </div> : <p className="empty">Recommendations become available after training.</p>}</Query>
    </Panel>
  </>;
}

function Rate({ label, value, icon }: { label: string; value: number; icon: React.ReactNode }) {
  return <div className="rate"><div className="rate-head"><span className="metric-icon">{icon}</span><span>{label}</span><strong>{percent(value)}</strong></div>
    <div className="meter" role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={value * 100}>
      <span style={{ width: `${value * 100}%` }} />
    </div>
  </div>;
}

export function Customers() {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [offset, setOffset] = useState(0);
  const limit = 20;
  const filters = new URLSearchParams({ search, category });
  const customers = useApi<Paged>(`/customers?${filters}&offset=${offset}&limit=${limit}`);
  const demographics = useApi<Record<string, Datum[]>>("/analytics/demographics");
  const categories = useApi<Datum[]>("/analytics/revenue");
  const discounts = useApi<Datum[]>("/analytics/discounts");
  const [group, setGroup] = useState("age_group");
  return <>
    <Title title="Customer analytics" subtitle="Explore demographics, purchase patterns, and observed customer records." dataset={source} />
    <div className="dashboard-grid">
      <Panel title="Customer breakdown" subtitle="Recorded customer count within the selected group" action={
        <select aria-label="Customer grouping" value={group} onChange={event => setGroup(event.target.value)}>
          {Object.entries({ age_group: "Age group", gender: "Gender", location: "Location", subscription_status: "Subscription",
            frequency_of_purchases: "Frequency", shipping_type: "Shipping", payment_method: "Payment method" })
            .map(([key, label]) => <option value={key} key={key}>{label}</option>)}
        </select>}>
        <Query result={demographics}>{data => <Bars data={data[group].slice(0, 10)} value="customers" />}</Query>
      </Panel>
      <Panel title="Discount and spending" subtitle="Snapshot means by discount status">
        <Query result={discounts}>{data => <Table rows={data} columns={[
          { key: "name", label: "Discount" }, { key: "customers", label: "Customers" },
          { key: "average_spend", label: "Avg. spend", render: v => money(Number(v), "USD", 2) },
        ]} />}</Query>
      </Panel>
    </div>
    <Panel title="Customer records" subtitle="Search by customer ID, location, or item">
      <div className="toolbar">
        <label className="search"><Search size={17} /><input aria-label="Search customers" value={search} maxLength={80}
          onChange={event => { setSearch(event.target.value); setOffset(0); }} placeholder="Search customers" /></label>
        <select aria-label="Product category" value={category} onChange={event => { setCategory(event.target.value); setOffset(0); }}>
          <option value="">All categories</option>
          {categories.data?.map(item => <option key={item.name}>{item.name}</option>)}
        </select>
        <a className="button secondary" href={`${API}/customers/export?${filters}`}><Download size={16} /> Export CSV</a>
      </div>
      <Query result={customers}>{data => <>
        <Table rows={data.items} columns={[
          { key: "customer_id", label: "Customer ID" }, { key: "age_group", label: "Age group" }, { key: "location", label: "Location" },
          { key: "item_purchased", label: "Product" }, { key: "category", label: "Category" },
          { key: "purchase_amount_usd", label: "Spend", render: v => money(Number(v)) },
          { key: "subscription_status", label: "Subscribed" }, { key: "previous_purchases", label: "Prior purchases" },
        ]} />
        <Pager offset={offset} total={data.total} limit={limit} update={setOffset} />
      </>}</Query>
    </Panel>
  </>;
}

type SegmentsData = { profiles: Row[]; pca: { x: number; y: number; segment: number }[]; comparison: Row[] };
type RfmData = { as_of: string; profiles: Row[]; cluster_cross_tab: Row[] };

export function Segments() {
  const segments = useApi<SegmentsData>("/segments");
  const rfm = useApi<RfmData>("/rfm");
  return <>
    <Title title="Customer segmentation" subtitle="Explore customer groups and the behaviors that distinguish them." dataset={source} />
    <Query result={segments}>{data => <>
      <div className="dashboard-grid">
        <Panel title="Cluster projection" subtitle="Two principal components from standardized customer features">
          <Points data={data.pca} />
        </Panel>
        <Panel title="Revenue contribution" subtitle="Recorded sales assigned to each cluster">
          <Bars data={data.profiles.map(row => ({ name: `Segment ${Number(row.segment) + 1}`, revenue: Number(row.revenue) }))}
            format={value => `$${Math.round(value / 1000)}k`} />
        </Panel>
      </div>
      <Panel title="Segment profiles"><Table rows={data.profiles} columns={[
        { key: "name", label: "Segment" }, { key: "customers", label: "Customers" },
        { key: "average_spend", label: "Avg. spend", render: v => money(Number(v), "USD", 2) },
        { key: "frequency_days", label: "Frequency proxy", render: v => v === null ? "—" : `${Math.round(Number(v))} days` },
        { key: "discount_share", label: "Discounted", render: v => percent(Number(v)) },
        { key: "subscription_share", label: "Subscribed", render: v => percent(Number(v)) },
        { key: "revenue_share", label: "Revenue share", render: v => percent(Number(v)) },
        { key: "action", label: "Suggested action" },
      ]} /></Panel>
      <Panel title="Clustering diagnostics"><Table rows={data.comparison} columns={[
        { key: "algorithm", label: "Algorithm" }, { key: "clusters", label: "Clusters" },
        { key: "silhouette", label: "Silhouette", render: v => typeof v === "number" ? v.toFixed(3) : "—" },
        { key: "davies_bouldin", label: "Davies–Bouldin", render: v => typeof v === "number" ? v.toFixed(3) : "—" },
        { key: "stability_ari", label: "Stability ARI", render: v => typeof v === "number" ? v.toFixed(3) : "—" },
      ]} /></Panel>
    </>}</Query>
    <Panel title="Historical RFM analysis" subtitle="Online Retail II · 180-day observation window · GBP">
      <Query result={rfm}>{data => <><p className="panel-note">As of {data.as_of}</p><Table rows={data.profiles} columns={[
        { key: "segment", label: "RFM score segment" }, { key: "customers", label: "Customers" },
        { key: "revenue_gbp", label: "Observed purchase value", render: v => money(Number(v), "GBP") },
      ]} /><details><summary>Compare rule-based segments with K-Means</summary><Table rows={data.cluster_cross_tab}
        columns={Object.keys(data.cluster_cross_tab[0] ?? {}).map(key => ({ key, label: key === "segment" ? "RFM segment" : `Cluster ${Number(key) + 1}` }))} />
      </details></>}</Query>
    </Panel>
  </>;
}
