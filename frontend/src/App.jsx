import { useEffect, useRef, useState } from "react";
import { api, streamGuia } from "./services/api";
import { getCurrentPosition, haversineKm } from "./services/geolocation";
import RoteiroForm, { initialForm } from "./components/RoteiroForm";
import MapaRota from "./components/MapaRota";
import GeminiMarkdown from "./components/GeminiMarkdown";
import { useNetworkStatus } from "./hooks/useNetworkStatus";
const ROOT = "/api/v1/roteiros";
const money = (n) =>
  Number(n).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
export default function App() {
  const [user, setUser] = useState(null),
    [form, setForm] = useState(initialForm),
    [history, setHistory] = useState([]),
    [selected, setSelected] = useState(null),
    [mapa, setMapa] = useState(null),
    [cost, setCost] = useState(null),
    [guia, setGuia] = useState(""),
    [guiaHistorico, setGuiaHistorico] = useState([]),
    [guiaPergunta, setGuiaPergunta] = useState(""),
    [guiaIdioma, setGuiaIdioma] = useState(
      localStorage.getItem("guide-language") || "pt",
    ),
    [preferenciasGuia, setPreferenciasGuia] = useState({
      ritmo: "moderado",
      acompanhantes: "",
      preferencias_gastronomicas: "",
      interesses_turisticos: "",
    }),
    [canalDespacho, setCanalDespacho] = useState("email"),
    [destinatarioDespacho, setDestinatarioDespacho] = useState(""),
    [estadoDespacho, setEstadoDespacho] = useState(null),
    [erroDespacho, setErroDespacho] = useState(""),
    [despachando, setDespachando] = useState(false),
    [loading, setLoading] = useState(false),
    [guideLoading, setGuideLoading] = useState(false),
    [error, setError] = useState(""),
    [destinos, setDestinos] = useState([]),
    [suggestions, setSuggestions] = useState([]),
    [dark, setDark] = useState(localStorage.getItem("theme") === "dark"),
    [saved, setSaved] = useState(null),
    [remaining, setRemaining] = useState(0);
  const googleButton = useRef(null),
    streamController = useRef(null),
    online = useNetworkStatus();
  const [routes, setRoutes] = useState([]),
    [routeIndex, setRouteIndex] = useState(0),
    [vehicle, setVehicle] = useState(initialForm);
  function clear() {
    streamController.current?.abort();
    setHistory([]);
    setSelected(null);
    setMapa(null);
    setCost(null);
    setGuia("");
    setGuiaHistorico([]);
    setGuiaPergunta("");
    setEstadoDespacho(null);
    setErroDespacho("");
  }
  function activate(u) {
    clear();
    setUser(u);
    localStorage.setItem("guia_user", JSON.stringify(u));
  }
  async function loadHistory(u = user) {
    if (u) setHistory(await api(ROOT, { user: u }));
  }
  async function visitor() {
    try {
      const r = await api("/api/v1/auth/demo", { method: "POST" });
      activate({ ...r.usuario, expiresAt: Date.now() + r.expires_in * 1000 });
    } catch (e) {
      setError(e.message);
    }
  }
  useEffect(() => {
    let cancelled = false;
    try {
      const stored = JSON.parse(localStorage.getItem("guia_user") || "null");
      setSaved(JSON.parse(localStorage.getItem("guia_google") || "null"));
      if (stored)
        api("/api/v1/auth/me", { user: stored })
          .then(() => {
            if (!cancelled) setUser(stored);
          })
          .catch(() => localStorage.removeItem("guia_user"));
    } catch {
      localStorage.removeItem("guia_user");
    }
    return () => {
      cancelled = true;
      streamController.current?.abort();
    };
  }, []);
  useEffect(() => {
    if (!user) return;
    loadHistory(user).catch((e) => setError(e.message));
    api(ROOT + "/destinos", { user })
      .then(setDestinos)
      .catch((e) => setError(e.message));
  }, [user]);
  useEffect(() => {
    if (!user?.visitante) return;
    const update = () => {
      const delta = (user.expiresAt || 0) - Date.now();
      setRemaining(Math.max(0, delta));
      if (delta <= 0) {
        clear();
        setUser(null);
        localStorage.removeItem("guia_user");
        setError("Sessão visitante expirada. Entre novamente.");
      }
    };
    update();
    const id = setInterval(update, 1000);
    return () => clearInterval(id);
  }, [user]);
  useEffect(() => {
    localStorage.setItem("theme", dark ? "dark" : "light");
  }, [dark]);
  useEffect(() => {
    localStorage.setItem("guide-language", guiaIdioma);
  }, [guiaIdioma]);
  useEffect(() => {
    const id = import.meta.env.VITE_GOOGLE_CLIENT_ID;
    if (!id) return;
    let disposed = false;
    const setup = () => {
      if (disposed || !googleButton.current) return;
      window.google.accounts.id.initialize({
        client_id: id,
        callback: async ({ credential }) => {
          try {
            const r = await api("/api/v1/auth/google", {
              method: "POST",
              body: { credential },
            });
            localStorage.setItem("guia_google", JSON.stringify(r.usuario));
            setSaved(r.usuario);
            activate(r.usuario);
          } catch (e) {
            setError(e.message);
          }
        },
      });
      window.google.accounts.id.renderButton(googleButton.current, {
        theme: "outline",
        size: "large",
      });
    };
    if (window.google?.accounts) setup();
    else {
      let script = document.getElementById("google-identity");
      if (!script) {
        script = document.createElement("script");
        script.id = "google-identity";
        script.src = "https://accounts.google.com/gsi/client";
        script.async = true;
        document.head.appendChild(script);
      }
      script.addEventListener("load", setup);
      return () => {
        disposed = true;
        script.removeEventListener("load", setup);
      };
    }
    return () => {
      disposed = true;
    };
  }, [user]);
  async function gps() {
    try {
      const position = await getCurrentPosition();
      const items = destinos
        .map((d) => ({ ...d, distance: haversineKm(position, d) }))
        .filter((d) => d.distance > 400)
        .sort((a, b) => a.distance - b.distance)
        .slice(0, 4);
      setSuggestions(items);
      if (!items.length)
        setError("Nenhum destino do catálogo atende ao filtro.");
    } catch (e) {
      setError(e.message);
    }
  }
  async function applyRoute(route, v) {
    if (route.altimetria?.pendente) {
      route = {
        ...route,
        altimetria: await api(ROOT + "/altimetria", {
          method: "POST",
          user,
          body: { geometria: route.geometria },
        }),
      };
    }
    setMapa(route);
    if (!route.distancia_km) {
      setCost(null);
      return;
    }
    const c = await api(ROOT + "/custos", {
      method: "POST",
      user,
      body: {
        ...v,
        distancia_km: route.distancia_km,
        penalizacao_percentual:
          route.altimetria?.penalizacao_consumo_percentual || 0,
      },
    });
    setCost(c);
    const interval = c.autonomia_por_carga * 0.82,
      paradas = [];
    for (let km = interval; km < route.distancia_km; km += interval)
      paradas.push({ progresso_km: Math.round(km) });
    setMapa({ ...route, paradas });
  }
  async function showTrip(trip, v = vehicle) {
    streamController.current?.abort();
    setGuia("");
    setSelected(trip);
    setCost(null);
    setMapa(null);
    const data = await api(ROOT + "/mapa-rota", {
      method: "POST",
      user,
      body: {
        origem_latitude: trip.origem_coordenadas[0],
        origem_longitude: trip.origem_coordenadas[1],
        destino_latitude: trip.destino_coordenadas[0],
        destino_longitude: trip.destino_coordenadas[1],
        autonomia_km:
          v.propulsao === "eletrico"
            ? v.capacidade_bateria * v.eficiencia_kwh
            : v.capacidade_tanque * v.consumo_medio,
      },
    });
    const all = [
      data,
      ...data.rotas_alternativas.map((r) => ({
        ...r,
        altimetria: { disponivel: false, pendente: true },
        paradas: [],
      })),
    ];
    setRoutes(all);
    setRouteIndex(0);
    await applyRoute(data, v);
  }
  async function submit(e) {
    e.preventDefault();
    if (loading) return;
    setLoading(true);
    setError("");
    try {
      setVehicle({ ...form });
      const response = await api(ROOT + "/planejar", {
        method: "POST",
        user,
        language: guiaIdioma,
        body: form,
        raw: true,
      });
      const trip = await response.json();
      await showTrip(trip, form);
      await loadHistory();
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }
  async function guide() {
    streamController.current?.abort();
    const controller = new AbortController();
    streamController.current = controller;
    setGuia("");
    setGuideLoading(true);
    let responseText = "";
    let fallback = false;
    const pergunta = guiaPergunta.trim();
    try {
      await streamGuia(
        {
          destino: selected.destino,
          dias_estadia: selected.dias_estadia,
          estilo_viagem: selected.estilo_viagem,
          idioma: guiaIdioma,
          preferencias: {
            ...preferenciasGuia,
            interesses_turisticos:
              preferenciasGuia.interesses_turisticos
                .split(",")
                .map((item) => item.trim())
                .filter(Boolean),
          },
          historico: guiaHistorico.slice(-20),
          pergunta,
          clima_info: selected.clima,
          atrativos: selected.atrativos.map((atrativo) => atrativo.nome),
          gastronomia: selected.gastronomia,
        },
        user,
        (event) => {
          if (event.chunk) {
            responseText += event.chunk;
            setGuia((text) => text + event.chunk);
          }
          if (event.fallback) fallback = true;
        },
        controller.signal,
        guiaIdioma,
      );
      if (!fallback && responseText.trim()) {
        setGuiaHistorico((history) =>
          [
            ...history,
            {
              role: "user",
              content: pergunta || "Crie o guia personalizado da viagem.",
            },
            { role: "assistant", content: responseText },
          ].slice(-20),
        );
        setGuiaPergunta("");
      }
    } catch (e) {
      if (e.name !== "AbortError")
        setError("O guia está indisponível. Tente novamente mais tarde.");
    } finally {
      if (streamController.current === controller) setGuideLoading(false);
    }
  }
  async function visited(id) {
    try {
      const visits = selected.visitas.includes(id)
        ? selected.visitas.filter((v) => v !== id)
        : [...selected.visitas, id];
      const trip = await api(ROOT + "/" + selected.id + "/visitas", {
        method: "PATCH",
        user,
        body: { visitas: visits },
      });
      setSelected(trip);
      await loadHistory();
    } catch (e) {
      setError(e.message);
    }
  }
  async function solicitarDespacho(event) {
    event.preventDefault();
    setDespachando(true);
    setErroDespacho("");
    setEstadoDespacho(null);
    try {
      const resultado = await api(ROOT + "/despachar", {
        method: "POST",
        user,
        body: {
          canal: canalDespacho,
          destinatario: destinatarioDespacho,
          roteiro: {
            origem: selected.origem,
            destino: selected.destino,
            dias_estadia: selected.dias_estadia,
            estilo_viagem: selected.estilo_viagem,
            resumo_rota: mapa?.distancia_km
              ? `${mapa.distancia_km} km · ${mapa.duracao_minutos} min`
              : "Distância indisponível",
            atrativos: selected.atrativos.map((atrativo) => atrativo.nome),
            gastronomia: selected.gastronomia,
            clima: {
              temperatura: selected.clima.temperatura || "N/D",
              sensacao: selected.clima.sensacao || "N/D",
              vento: selected.clima.vento || "N/D",
            },
          },
        },
      });
      setEstadoDespacho(resultado);
      setDestinatarioDespacho("");
    } catch (e) {
      setErroDespacho(
        e.message || "Não foi possível solicitar o envio neste momento.",
      );
    } finally {
      setDespachando(false);
    }
  }
  async function atualizarEstadoDespacho() {
    if (!estadoDespacho?.despacho_id) return;
    try {
      const result = await api(
        ROOT + "/despachos/" + estadoDespacho.despacho_id,
        { user },
      );
      setEstadoDespacho(result);
    } catch {
      setErroDespacho("Não foi possível consultar o estado do envio.");
    }
  }
  async function restore() {
    try {
      await api("/api/v1/auth/me", { user: saved });
      activate(saved);
    } catch {
      setError("Entre novamente com o Google para restaurar a conta.");
    }
  }
  async function logout() {
    try {
      await api("/api/v1/auth/logout", { method: "POST", user });
    } catch {}
    clear();
    setUser(null);
    setSaved(null);
    localStorage.removeItem("guia_user");
    localStorage.removeItem("guia_google");
  }
  return (
    <main className={dark ? "app dark" : "app"}>
      <header className="topbar">
        <h1 className="travel-brand"><span aria-hidden="true">✳</span> Guia do Turista <small>V3</small></h1>
        <button onClick={() => setDark(!dark)} aria-label="Alternar tema">
          {dark ? "Tema claro" : "Tema escuro"}
        </button>
        {user && (
          <>
            <span>
              {user.nome}{" "}
              {user.visitante && `· ${Math.ceil(remaining / 60000)} min`}
            </span>
            {!user.visitante && (
              <button onClick={visitor}>Usar como visitante</button>
            )}
            {user.visitante && saved && (
              <button onClick={restore}>Voltar para {saved.nome}</button>
            )}
            <button onClick={logout}>Sair</button>
          </>
        )}
        <div ref={googleButton} />
      </header>
      {error && (
        <p role="alert" className="error">
          {error}
          <button onClick={() => setError("")}>Fechar</button>
        </p>
      )}
      {!online && <p role="status">Você está offline.</p>}
      {!user ? (
        <section className="hero travel-hero">
          <span className="travel-kicker">EXPLORE • DESCUBRA • VIAJE</span>
          <h2>Explore o Brasil com um roteiro seu.</h2>
          <p>Mapas, clima, custos e um guia para a viagem.</p>
          <button className="primary-button" onClick={visitor}>
            Entrar como visitante
          </button>
          {!import.meta.env.VITE_GOOGLE_CLIENT_ID && (
            <p>Login Google disponível após configurar o Client ID.</p>
          )}
        </section>
      ) : (
        <>
          <section className="hero travel-hero">
            <span className="travel-kicker">SEU PLANEJADOR DE VIAGENS</span>
            <h2>Seu próximo destino começa aqui.</h2>
            <p>Planeje a rota e confirme as condições antes de viajar.</p>
          </section>
          <RoteiroForm
            form={form}
            setForm={setForm}
            loading={loading}
            onSubmit={submit}
            onGPS={gps}
            sugestoes={destinos}
          />
          {suggestions.length > 0 && (
            <section className="panel">
              <h2>Destinos sugeridos</h2>
              {suggestions.map((d) => (
                <button
                  key={d.cidade}
                  onClick={() =>
                    setForm({
                      ...form,
                      destino_cidade: d.cidade,
                      destino_uf: d.uf,
                    })
                  }
                >
                  {d.cidade} / {d.uf} · {Math.round(d.distance)} km em linha
                  reta
                </button>
              ))}
            </section>
          )}
          {selected && (
            <section className="panel">
              <h2>
                {selected.origem} → {selected.destino}
              </h2>
              <p>
                🌡 {selected.clima.temperatura} · Sensação{" "}
                {selected.clima.sensacao || "N/D"} · Vento{" "}
                {selected.clima.vento}
              </p>
              {routes.length > 1 && (
                <label>
                  Rota
                  <select
                    value={routeIndex}
                    onChange={async (e) => {
                      const index = Number(e.target.value);
                      setRouteIndex(index);
                      try {
                        await applyRoute(routes[index], vehicle);
                      } catch (err) {
                        setError(err.message);
                      }
                    }}
                  >
                    {routes.map((r, i) => (
                      <option key={i} value={i}>
                        Sugestão {i + 1}: {r.distancia_km} km ·{" "}
                        {r.duracao_minutos} min
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <MapaRota rota={mapa} />
              {cost && (
                <div className="metrics">
                  <span>Total {money(cost.custo_total)}</span>
                  <span>Por pessoa {money(cost.custo_por_passageiro)}</span>
                  <span>Autonomia {cost.autonomia_por_carga} km</span>
                  <span>Distância {mapa.distancia_km} km</span>
                </div>
              )}
              <p>
                Paradas são projeções com reserva de 18%; não representam postos
                verificados.
              </p>
              <details>
                <summary>Topografia e relevo</summary>
                {mapa?.altimetria?.disponivel ? (
                  <>
                    <p>
                      Subidas: {mapa.altimetria.ganho_subida_m} m · Descidas:{" "}
                      {mapa.altimetria.perda_descida_m} m · Máxima:{" "}
                      {mapa.altimetria.altitude_maxima_m} m · Desnível líquido:{" "}
                      {mapa.altimetria.desnivel_liquido_m} m
                    </p>
                    <p>
                      Ajuste estimado no consumo: +
                      {mapa.altimetria.penalizacao_consumo_percentual}%
                    </p>
                    <svg
                      viewBox="0 0 500 100"
                      role="img"
                      aria-label="Perfil de elevação"
                    >
                      <polyline
                        fill="none"
                        stroke="#df5e35"
                        strokeWidth="3"
                        points={(mapa.altimetria.elevacoes_m || [])
                          .map(
                            (v, i, a) =>
                              `${(i * 500) / Math.max(1, a.length - 1)},${95 - ((v - Math.min(...a)) * 85) / Math.max(1, Math.max(...a) - Math.min(...a))}`,
                          )
                          .join(" ")}
                      />
                    </svg>
                  </>
                ) : (
                  <p>
                    Dados indisponíveis para esta rota; cálculo sem ajuste de
                    relevo.
                  </p>
                )}
              </details>
              <div className="actions">
                <a
                  target="_blank"
                  rel="noreferrer"
                  href={
                    "https://www.google.com/maps/dir/?api=1&origin=" +
                    encodeURIComponent(selected.origem) +
                    "&destination=" +
                    encodeURIComponent(selected.destino) +
                    "&travelmode=driving"
                  }
                >
                  Abrir no Google Maps
                </a>
                <button disabled={guideLoading} onClick={guide}>
                  {guideLoading ? "Gerando…" : "Gerar guia com IA"}
                </button>
              </div>
              <section className="guide-panel" aria-label="Guia conversacional">
                <h3>Personalizar guia Gemini</h3>
                <label>
                  Idioma do guia
                  <select
                    value={guiaIdioma}
                    onChange={(event) => setGuiaIdioma(event.target.value)}
                  >
                    <option value="pt">Português</option>
                    <option value="en">English</option>
                    <option value="es">Español</option>
                    <option value="fr">Français</option>
                    <option value="zh">中文 (普通话)</option>
                    <option value="hi">हिन्दी</option>
                    <option value="ar">العربية</option>
                    <option value="ru">Русский</option>
                  </select>
                </label>
                <details>
                  <summary>Preferências de viagem</summary>
                  <label>
                    Ritmo da viagem
                    <select
                      value={preferenciasGuia.ritmo}
                      onChange={(event) =>
                        setPreferenciasGuia({
                          ...preferenciasGuia,
                          ritmo: event.target.value,
                        })
                      }
                    >
                      <option value="tranquilo">Tranquilo</option>
                      <option value="moderado">Moderado</option>
                      <option value="intenso">Intenso</option>
                    </select>
                  </label>
                  <label>
                    Acompanhantes
                    <input
                      maxLength={160}
                      value={preferenciasGuia.acompanhantes}
                      onChange={(event) =>
                        setPreferenciasGuia({
                          ...preferenciasGuia,
                          acompanhantes: event.target.value,
                        })
                      }
                      placeholder="Ex.: família com crianças"
                    />
                  </label>
                  <label>
                    Preferências gastronômicas
                    <input
                      maxLength={300}
                      value={preferenciasGuia.preferencias_gastronomicas}
                      onChange={(event) =>
                        setPreferenciasGuia({
                          ...preferenciasGuia,
                          preferencias_gastronomicas: event.target.value,
                        })
                      }
                      placeholder="Ex.: vegetariana, sem lactose"
                    />
                  </label>
                  <label>
                    Interesses turísticos (separados por vírgula)
                    <input
                      maxLength={500}
                      value={preferenciasGuia.interesses_turisticos}
                      onChange={(event) =>
                        setPreferenciasGuia({
                          ...preferenciasGuia,
                          interesses_turisticos: event.target.value,
                        })
                      }
                      placeholder="Ex.: museus, natureza, arquitetura"
                    />
                  </label>
                </details>
                {guiaHistorico.length > 0 && (
                  <div className="gemini-history" aria-label="Histórico da conversa">
                    {guiaHistorico
                      .filter(
                        (message) =>
                          message.role !== "assistant" ||
                          message.content !== guia,
                      )
                      .map((message, index) => (
                        <article
                          className={`gemini-message gemini-message-${message.role}`}
                          key={`${index}-${message.role}`}
                          dir={guiaIdioma === "ar" ? "rtl" : "auto"}
                        >
                          <strong>
                            {message.role === "user" ? "Você" : "Guia"}:
                          </strong>
                          {message.role === "assistant" ? (
                            <GeminiMarkdown
                              content={message.content}
                              language={guiaIdioma}
                            />
                          ) : (
                            <p>
                              <bdi dir="auto">{message.content}</bdi>
                            </p>
                          )}
                        </article>
                      ))}
                  </div>
                )}
                <label>
                  Pergunte ou solicite um ajuste
                  <textarea
                    maxLength={1000}
                    value={guiaPergunta}
                    onChange={(event) => setGuiaPergunta(event.target.value)}
                    placeholder="Ex.: reduza o ritmo e sugira opções adequadas para crianças"
                  />
                </label>
                <button
                  type="button"
                  disabled={guideLoading}
                  onClick={guide}
                >
                  {guideLoading
                    ? "Gerando…"
                    : guiaHistorico.length
                      ? "Enviar pergunta"
                      : "Gerar guia personalizado"}
                </button>
                <article className="gemini-current" aria-live="polite">
                  <GeminiMarkdown content={guia} language={guiaIdioma} />
                </article>
              </section>
              <form className="dispatch-form" onSubmit={solicitarDespacho}>
                <h3>Enviar roteiro</h3>
                <label>
                  Canal
                  <select
                    value={canalDespacho}
                    onChange={(event) => setCanalDespacho(event.target.value)}
                  >
                    <option value="email">E-mail</option>
                    <option value="whatsapp">WhatsApp</option>
                  </select>
                </label>
                <label>
                  {canalDespacho === "email" ? "E-mail do destinatário" : "Telefone (formato +5511999999999)"}
                  <input
                    type={canalDespacho === "email" ? "email" : "tel"}
                    required
                    maxLength={254}
                    pattern={
                      canalDespacho === "whatsapp"
                        ? "\\+[1-9][0-9]{7,14}"
                        : undefined
                    }
                    value={destinatarioDespacho}
                    onChange={(event) =>
                      setDestinatarioDespacho(event.target.value)
                    }
                  />
                </label>
                <button type="submit" disabled={despachando}>
                  {despachando ? "Solicitando…" : "Solicitar envio"}
                </button>
                {estadoDespacho && (
                  <div role="status">
                    {estadoDespacho.status === "solicitacao_recebida" &&
                      "Solicitação recebida. Isso não confirma a entrega."}
                    {estadoDespacho.status === "processando" &&
                      "Em processamento; a entrega ainda não foi confirmada."}
                    {estadoDespacho.status === "entregue" &&
                      "Entrega confirmada pelo provedor."}
                    {estadoDespacho.status === "falhou" &&
                      "Não foi possível concluir o processamento. Tente novamente."}
                    {estadoDespacho.status !== "entregue" &&
                      estadoDespacho.status !== "falhou" && (
                        <button
                          type="button"
                          onClick={atualizarEstadoDespacho}
                        >
                          Atualizar estado
                        </button>
                      )}
                  </div>
                )}
                {erroDespacho && <p role="alert">{erroDespacho}</p>}
              </form>
              <h3>Atrativos</h3>
              {selected.atrativos.length ? (
                selected.atrativos.map((a) => (
                  <label key={a.id}>
                    <input
                      type="checkbox"
                      checked={selected.visitas.includes(a.id)}
                      onChange={() => visited(a.id)}
                    />
                    {a.nome}
                  </label>
                ))
              ) : (
                <p>Destino sem atrativos no catálogo local.</p>
              )}
              <h3>Gastronomia</h3>
              <p>
                {selected.gastronomia.join(" · ") ||
                  "Destino sem gastronomia no catálogo local."}
              </p>
            </section>
          )}
          <section className="panel saved-trips">
            <h2>Viagens salvas</h2>
            {!history.length && <p>Nenhuma viagem salva.</p>}
            {history.map((t) => (
              <article className="route-card" key={t.id}>
                <span>
                  {t.origem} → {t.destino}
                </span>
                <button
                  disabled={loading}
                  onClick={async () => {
                    setLoading(true);
                    try {
                      await showTrip(t);
                    } catch (e) {
                      setError(e.message);
                    } finally {
                      setLoading(false);
                    }
                  }}
                >
                  Abrir
                </button>
                <button
                  onClick={async () => {
                    try {
                      await api(ROOT + "/" + t.id, { method: "DELETE", user });
                      if (selected?.id === t.id) {
                        setSelected(null);
                        streamController.current?.abort();
                      }
                      await loadHistory();
                    } catch (e) {
                      setError(e.message);
                    }
                  }}
                >
                  Excluir
                </button>
              </article>
            ))}
          </section>
        </>
      )}
      <footer>
        Projeto acadêmico · FastAPI + React · Dados e custos sujeitos a
        confirmação.
      </footer>
    </main>
  );
}
