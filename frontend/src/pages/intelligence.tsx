import { useState, type FormEvent, type ReactNode } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, LockKeyhole } from "lucide-react";
import { predict, request, useApi, type Model, type Paged, type Row } from "../api";
import { Bars, Button, Metric, ModelSelect, Pager, Panel, Query, Status, Table, Title, human, money, num, percent } from "../components";

type Field = { name: string; title: string; value: number; min: number; max: number; step?: number };

function Fields({ fields }: { fields: Field[] }) {
  return <>{fields.map(field => <label key={field.name}>{field.title}
    <input type="number" name={field.name} defaultValue={field.value} min={field.min} max={field.max} step={field.step ?? 1} required />
  </label>)}</>;
}

function Prediction<T>({ path, scope, numeric = [], children, show }: {
  path: string; scope: string; numeric?: string[]; children: ReactNode; show: (value: T) => ReactNode;
}) {
  const models = useApi<Model[]>("/models");
  const result = useMutation({ mutationFn: (values: Record<string, string | number>) => predict<T>(path, values) });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const values = Object.fromEntries([...fields].filter(([, value]) => value !== "")
      .map(([key, value]) => [key, numeric.includes(key) ? Number(value) : String(value)]));
    result.mutate(values);
  }
  const eligible = models.data?.filter(model => model.category === scope && model.details.inference_supported !== false) ?? [];
  return <>
    <form onSubmit={submit} className="predict-form">
      {children}
      <ModelSelect rows={eligible} scope={scope} />
      <div className="form-actions"><Button type="submit" disabled={!eligible.length || result.isPending}>
        {result.isPending ? "Scoring…" : "Run prediction"} <ArrowRight size={15} />
      </Button></div>
    </form>
    {models.isError && <Status message={models.error.message} />}
    {models.isSuccess && eligible.length === 0 && <Status message="Train a model for the active dataset to enable prediction." />}
    {result.isError && <Status message={result.error.message} />}
    {result.isSuccess && <div className="prediction" aria-live="polite">{show(result.data)}</div>}
  </>;
}

const churnFields = [
  { name: "recency_days", title: "Days since last order", value: 30, min: 0, max: 180 },
  { name: "frequency", title: "Order count", value: 4, min: 1, max: 100000 },
  { name: "monetary_gbp", title: "Purchase value (GBP)", value: 800, min: 0.01, max: 100000000, step: 0.01 },
  { name: "average_order_gbp", title: "Average order (GBP)", value: 200, min: 0.01, max: 100000000, step: 0.01 },
  { name: "tenure_days", title: "Days from first to last order", value: 110, min: 0, max: 180 },
  { name: "product_diversity", title: "Distinct products", value: 20, min: 1, max: 100000 },
  { name: "average_gap_days", title: "Mean order gap (days)", value: 36.67, min: 0, max: 180, step: 0.01 },
  { name: "recent_invoice_share", title: "Recent order share (0–1)", value: 0.5, min: 0, max: 1, step: 0.01 },
  { name: "recent_spend_share", title: "Recent spend share (0–1)", value: 0.5, min: 0, max: 1, step: 0.01 },
];

type ChurnData = Paged & { selected: string; as_of: string; risk_distribution: Record<string, number>; action: string };
type ChurnPrediction = { probability: number; risk: string; model_id: string; feature_perturbations: Record<string, number>; action: string };

export function Churn() {
  const [risk, setRisk] = useState("");
  const [offset, setOffset] = useState(0);
  const data = useApi<ChurnData>(`/churn/results?risk=${risk}&offset=${offset}&limit=15`);
  const models = useApi<Model[]>("/models");
  return <>
    <Title title="Churn intelligence" subtitle="Estimate inactivity over the next 90 days from the previous 180 days of orders." dataset="online_retail_ii" />
    <Query result={data}>{result => <>
      <div className="dashboard-grid">
        <Panel title="Inactivity risk distribution" subtitle={`Historical scoring as of ${result.as_of}`}>
          <Bars data={Object.entries(result.risk_distribution).map(([name, customers]) => ({ name, customers }))} value="customers" />
        </Panel>
        <Panel title="Model feature importance" subtitle="Held-out permutation importance for the selected model">
          <Query result={models}>{entries => <Table rows={Object.entries(entries.find(m => m.id === result.selected)?.details.feature_importance ?? {})
            .sort((a, b) => b[1] - a[1]).slice(0, 6).map(([name, value]) => ({ name: human(name), value: value.toFixed(4) }))}
            columns={[{ key: "name", label: "Feature" }, { key: "value", label: "Mean PR-AUC drop" }]} />}</Query>
        </Panel>
      </div>
      <Panel title="Historical customer scores" subtitle={result.action} action={
        <select aria-label="Risk category" value={risk} onChange={event => { setRisk(event.target.value); setOffset(0); }}>
          <option value="">All risks</option><option>High</option><option>Elevated</option><option>Lower</option>
        </select>}>
        <Table rows={result.items} columns={[
          { key: "customer_id", label: "Customer ID" }, { key: "risk", label: "Risk" },
          { key: "probability", label: "Inactivity probability", render: v => percent(Number(v)) },
          { key: "recency_days", label: "Days since order" }, { key: "frequency", label: "Orders" },
          { key: "monetary_gbp", label: "Recorded spend", render: v => money(Number(v), "GBP") },
        ]} /><Pager offset={offset} total={result.total} limit={15} update={setOffset} />
      </Panel>
    </>}</Query>
    <Panel title="Score a customer" subtitle="Recent shares use the last 60 days of the 180-day observation window.">
      <Prediction<ChurnPrediction> path="/churn/predict" scope="churn" numeric={churnFields.map(field => field.name)}
        show={result => <>
          <strong>{percent(result.probability)} · {result.risk} risk</strong>
          <p>{human(result.model_id)} · {result.action}</p>
          {Object.keys(result.feature_perturbations).length > 0 && <p>Largest individual feature perturbations: {
            Object.entries(result.feature_perturbations).map(([name, value]) => `${human(name)} ${value >= 0 ? "+" : ""}${(value * 100).toFixed(1)} pp`).join(", ")
          }</p>}
        </>}><Fields fields={churnFields} /></Prediction>
    </Panel>
  </>;
}

type SpendPrediction = { amount: number; currency: string; model_id: string; test_metrics: { mae: number; rmse: number; r2: number } };

export function Spending() {
  const options = useApi<Record<string, string[]>>("/spending/options");
  const models = useApi<Model[]>("/models");
  return <>
    <Title title="Spending prediction" subtitle="Estimate an individual purchase amount from available shopper and seasonal features." dataset="shopping_snapshot" />
    <Panel title="Purchase amount estimate" subtitle="Inputs are limited to profile, prior purchases, and season.">
      <Query result={options}>{data =>
        <Prediction<SpendPrediction> path="/spending/predict" scope="spending" numeric={["age", "previous_purchases"]}
          show={result => <><strong>{money(result.amount, result.currency, 2)}</strong><p>{human(result.model_id)} · Held-out MAE {money(result.test_metrics.mae, result.currency, 2)}</p></>}>
          <Fields fields={[
            { name: "age", title: "Age", value: 35, min: 0, max: 120 },
            { name: "previous_purchases", title: "Previous purchases", value: 15, min: 0, max: 100000 },
          ]} />
          {Object.entries(data).map(([field, values]) => <label key={field}>{human(field)}
            <select name={field} required>{values.map(value => <option key={value}>{value}</option>)}</select>
          </label>)}
        </Prediction>
      }</Query>
    </Panel>
    <Panel title="Spending model comparison" subtitle="Held-out metrics for the recorded purchase amount">
      <Query result={models}>{data => <Table rows={data.filter(m => m.category === "spending").map(row => ({
        name: human(row.algorithm), mae: Number(row.metrics.mae), rmse: Number(row.metrics.rmse), r2: Number(row.metrics.r2),
      }))} columns={[
        { key: "name", label: "Algorithm" }, { key: "mae", label: "MAE", render: v => money(Number(v), "USD", 2) },
        { key: "rmse", label: "RMSE", render: v => money(Number(v), "USD", 2) },
        { key: "r2", label: "R²", render: v => Number(v).toFixed(3) },
      ]} />}</Query>
    </Panel>
  </>;
}

type AnomalyData = Paged & { comparison: Row[]; distribution: { score: number; count: number }[] };
type AnomalyPrediction = { score: number; flagged: boolean; model_id: string };

export function Anomalies() {
  const [method, setMethod] = useState("");
  const [offset, setOffset] = useState(0);
  const [key, setKey] = useState("");
  const queryClient = useQueryClient();
  const path = `/anomalies?method=${method}&offset=${offset}&limit=16`;
  const data = useApi<AnomalyData>(path);
  const review = useMutation({
    mutationFn: (values: { id: Row[string]; method: Row[string]; status: string }) =>
      request(`/anomalies/${values.method}/${values.id}`, {
        method: "PATCH", headers: { "Content-Type": "application/json", "X-Admin-Key": key },
        body: JSON.stringify({ status: values.status }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [path] }),
  });
  return <>
    <Title title="Anomaly detection" subtitle="Inspect unusual shopping observations and record their review status." dataset="shopping_snapshot" />
    <Query result={data}>{result => <>
      <div className="dashboard-grid">
        <Panel title="Anomaly score distribution" subtitle="Local Outlier Factor · training observations">
          <Bars data={result.distribution.map(row => ({ name: row.score.toFixed(2), count: row.count }))} value="count" />
        </Panel>
        <Panel title="Detection methods" subtitle="Statistical flags across the same observations">
          <Table rows={result.comparison} columns={[
            { key: "method", label: "Method", render: v => human(String(v)) },
            { key: "flagged", label: "Flagged" }, { key: "flagged_share", label: "Share", render: v => percent(Number(v)) },
          ]} />
        </Panel>
      </div>
      <Panel title="Review queue" subtitle="A flag identifies a deviation that merits human review.">
        <div className="toolbar">
          <select aria-label="Detection method" value={method} onChange={event => { setMethod(event.target.value); setOffset(0); }}>
            <option value="">All methods</option><option value="isolation-forest">Isolation Forest</option>
            <option value="local-outlier-factor">Local Outlier Factor</option>
          </select>
          <label className="search"><LockKeyhole size={16} /><input type="password" value={key} onChange={event => setKey(event.target.value)}
            placeholder="Admin key for review" aria-label="Admin key for review" /></label>
        </div>
        {review.isError && <Status message={review.error.message} />}
        <Table rows={result.items} columns={[
          { key: "customer_id", label: "Customer ID" }, { key: "method", label: "Method", render: v => human(String(v)) },
          { key: "score", label: "Score", render: v => Number(v).toFixed(4) },
          { key: "unusual_feature", label: "Unusual field", render: v => human(String(v)) },
          { key: "purchase_amount_usd", label: "Amount", render: v => money(Number(v)) },
          { key: "status", label: "Status", render: (value, row) => <select aria-label={`Review status for ${row.customer_id}`}
            value={String(value)} disabled={!key || review.isPending}
            onChange={event => review.mutate({ id: row.customer_id, method: row.method, status: event.target.value })}>
            <option value="pending">Pending</option><option value="reviewed">Reviewed</option><option value="dismissed">Dismissed</option>
          </select> },
        ]} /><Pager offset={offset} total={result.total} limit={16} update={setOffset} />
      </Panel>
    </>}</Query>
    <Panel title="Score an observation"><Prediction<AnomalyPrediction> path="/anomalies/predict" scope="anomalies"
      numeric={["purchase_amount_usd", "previous_purchases", "purchase_frequency_days"]}
      show={result => <><strong>{result.flagged ? "Flagged for review" : "Within the model threshold"}</strong><p>Score {result.score.toFixed(4)}</p></>}>
      <Fields fields={[
        { name: "purchase_amount_usd", title: "Purchase amount (USD)", value: 60, min: 0.01, max: 1000000, step: 0.01 },
        { name: "previous_purchases", title: "Previous purchases", value: 20, min: 0, max: 100000 },
        { name: "purchase_frequency_days", title: "Purchase frequency proxy (days)", value: 30, min: 1, max: 365 },
      ]} />
    </Prediction></Panel>
  </>;
}

type Topic = { id: number; terms: string[]; reviews: number; sentiment: Record<string, number>; examples: Row[] };
type ReviewPrediction = { sentiment: string; model_id: string; scores?: Record<string, number> };

export function Reviews() {
  const [topicMethod, setTopicMethod] = useState("nmf");
  const overview = useApi<{ distribution: Record<string, number>; training_texts: number }>("/sentiment/overview");
  const topics = useApi<Topic[]>(`/reviews/topics?method=${topicMethod}`);
  return <>
    <Title title="Review intelligence" subtitle="Understand rating-derived sentiment and recurring themes in written apparel reviews." dataset="womens_clothing_reviews" />
    <Query result={overview}>{data => <div className="metrics-grid review-grid">
      {["positive", "neutral", "negative"].map(key => <Metric key={key} label={key} value={num(data.distribution[key] ?? 0)} note="Rating-derived sentiment" />)}
    </div>}</Query>
    <Panel title="Predict review sentiment" subtitle="Enter a written review to score it with a classical, RNN, or LSTM classifier.">
      <Prediction<ReviewPrediction> path="/sentiment/predict" scope="sentiment" show={result => <>
        <strong>{result.sentiment}</strong><p>{human(result.model_id)}</p>
        {result.scores && <p>{Object.entries(result.scores).map(([label, value]) => `${label} ${percent(value)}`).join(" · ")}</p>}
      </>}><label className="wide">Review text<textarea name="text" maxLength={4000} required rows={4} placeholder="Describe the fit, fabric, or experience…" /></label></Prediction>
    </Panel>
    <Panel title="Review topics" subtitle="Top terms, sentiment counts, and representative examples" action={
      <select aria-label="Topic model" value={topicMethod} onChange={event => setTopicMethod(event.target.value)}>
        <option value="nmf">NMF</option><option value="lda">LDA</option>
      </select>}>
      <Query result={topics}>{data => <div className="recommendations">
        {data.map(topic => <details key={topic.id}><summary>
          <span>{topic.terms.slice(0, 4).join(" · ")}</span><span className="tag">{num(topic.reviews)} reviews</span>
        </summary><p>{Object.entries(topic.sentiment).map(([label, value]) => `${num(value)} ${label}`).join(" · ")}</p>
          {topic.examples.map(example => <blockquote key={String(example.review_id)}>{example.review_text}</blockquote>)}
        </details>)}
      </div>}</Query>
    </Panel>
  </>;
}
