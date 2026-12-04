
import { memo, useEffect, useMemo, useRef } from "react";
import {
  createElementObject,
  createPathComponent,
  extendContext,
} from "@react-leaflet/core";
import {
  MapContainer,
  Polyline,
  TileLayer,
  CircleMarker,
  Tooltip,
  Marker,
  Popup,
  useMap,
} from "react-leaflet";
import { MarkerClusterGroup as LeafletMarkerClusterGroup } from "leaflet.markercluster";
import L from "leaflet";
import { haversineKm } from "../services/geolocation";
import "leaflet/dist/leaflet.css";

const iconePosto = L.divIcon({
  className: "anp-marker",
  html: `
    <div style="
      background: #15803d;
      color: white;
      border: 2px solid white;
      border-radius: 50%;
      width: 28px;
      height: 28px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 15px;
      box-shadow: 0 2px 5px #0005;
    ">⛽</div>
  `,
  iconSize: [28, 28],
  iconAnchor: [14, 14],
  popupAnchor: [0, -14],
});

const iconeAgrupamento = (cluster) =>
  L.divIcon({
    className: "anp-cluster-icon",
    html: `<span>${cluster.getChildCount()}</span>`,
    iconSize: [42, 42],
  });

const GrupoPostos = createPathComponent(
  function createGrupoPostos({ children: _children, ...options }, context) {
    const group = new LeafletMarkerClusterGroup(options);

    return createElementObject(
      group,
      extendContext(context, {
        layerContainer: group,
        overlayContainer: group,
      }),
    );
  },
);

const opcoesAgrupamento = {
  maxClusterRadius: 60,
  iconCreateFunction: iconeAgrupamento,
  clusterLabel: (count) => `${count} postos ANP`,
  zoomToBoundsOnClick: true,
  spiderfyOnMaxZoom: true,
  showCoverageOnHover: false,
  animate: true,
  spiderLegPolylineOptions: {
    color: "#15803d",
    weight: 2,
    opacity: 0.7,
  },
};

const opcoesLinhaRota = {
  color: "#df5e35",
};

function Enquadrar({ positions }) {
  const map = useMap();

  useEffect(() => {
    if (positions.length > 0) {
      map.invalidateSize();
      map.fitBounds(positions, {
        padding: [25, 25],
      });
    }
  }, [map, positions]);

  return null;
}

export function pontoNaDistancia(positions, km) {
  let soma = 0;

  for (let i = 1; i < positions.length; i++) {
    const a = positions[i - 1],
      b = positions[i],
      d = haversineKm(
        { latitude: a[0], longitude: a[1] },
        { latitude: b[0], longitude: b[1] },
      );

    if (soma + d >= km) {
      const t = d ? (km - soma) / d : 0;

      return [
        a[0] + t * (b[0] - a[0]),
        a[1] + t * (b[1] - a[1]),
      ];
    }

    soma += d;
  }

  return positions.at(-1);
}

function formatarCNPJ(cnpj) {
  const valor = String(cnpj ?? "");

  if (!/^\d{14}$/.test(valor)) {
    return valor || "Não informado";
  }

  return valor.replace(
    /^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/,
    "$1.$2.$3/$4-$5",
  );
}

function formatarValorOriginal(valor, presente) {
  if (!presente) return "Campo ausente na resposta da ANP.";
  if (valor == null || valor === "") {
    return "Campo presente, sem valor informado.";
  }
  if (typeof valor === "object") return JSON.stringify(valor);
  return String(valor);
}

function PopupPosto({ posto }) {
  const combustiveis = Array.isArray(posto.combustiveis)
    ? posto.combustiveis
    : [];
  const alertas = Array.isArray(posto.alertas_identificados)
    ? posto.alertas_identificados
    : [];
  const classificacao = posto.classificacao_operacional;
  const classificacoes = {
    sem_alerta_identificado: {
      classe: "sem-alerta",
      titulo: "Sem alerta identificado",
      descricao:
        "Isso não confirma regularidade, qualidade ou disponibilidade atuais.",
    },
    com_alerta: {
      classe: "com-alerta",
      titulo: "Com alerta",
      descricao:
        "Verifique os alertas e confirme as informações antes de abastecer.",
    },
    nao_recomendado: {
      classe: "nao-recomendado",
      titulo: "Não recomendado para abastecimento",
      descricao:
        "As informações disponíveis indicam impedimento operacional. Confirme a situação atual com a ANP.",
    },
  };
  const resumoClassificacao = classificacoes[classificacao] || {
    classe: "indisponivel",
    titulo: "Classificação indisponível",
    descricao: "Não há dados suficientes para exibir uma classificação.",
  };
  const situacaoPresente =
    posto.situacao_regulatoria_presente ??
    (posto.situacao_regulatoria != null &&
      posto.situacao_regulatoria !== "");
  const observacaoPresente =
    posto.observacao_anp_presente ??
    (posto.observacao_anp != null && posto.observacao_anp !== "");
  const sigafPresente =
    posto.status_sigaf_presente ??
    (posto.status_sigaf != null && posto.status_sigaf !== "");
  const pmqcPresente =
    posto.inadimplencia_pmqc_presente ??
    (posto.inadimplencia_pmqc != null);
  const pmqcResumo = !pmqcPresente
    ? "Campo ausente na resposta da ANP."
    : posto.inadimplencia_pmqc_registrada
      ? "Registro de inadimplência retornado pela ANP."
      : Array.isArray(posto.inadimplencia_pmqc) &&
          posto.inadimplencia_pmqc.length === 0
        ? "A ANP retornou uma lista vazia nesta consulta."
        : "Nenhum registro de inadimplência identificado no valor recebido.";
  const situacaoOriginal =
    posto.codigo_situacao_regulatoria ??
    posto.situacao_regulatoria;

  return (
    <div className="anp-popup">
      <h3>{posto.razao_social || "Posto ANP"}</h3>

      <p>
        <strong>CNPJ:</strong>{" "}
        {formatarCNPJ(posto.cnpj)}
      </p>

      <p>
        <strong>Município:</strong>{" "}
        {posto.municipio || "Não informado"} - {posto.uf}
      </p>

      <p>
        <strong>Endereço:</strong>{" "}
        {posto.endereco || "Não informado"}
      </p>

      <p>
        <strong>Autorização:</strong>{" "}
        {posto.autorizacao || "Não informada"}
      </p>

      <p>
        <strong>Tempo de autorização:</strong>{" "}
        {posto.tempo_autorizacao_anos != null
          ? `${posto.tempo_autorizacao_anos} anos`
          : "Não informado"}
      </p>

      <p>
        <strong>Índice cadastral:</strong>{" "}
        {posto.avaliacao?.pontuacao != null
          ? `${posto.avaliacao.pontuacao}/100`
          : "Não disponível"}
      </p>

      <p>
        <strong>Distância aproximada da rota:</strong>{" "}
        {posto.distancia_rota_km != null
          ? `${posto.distancia_rota_km} km`
          : "Não informada"}
      </p>

      <p>
        <strong>Combustíveis cadastrados:</strong>
      </p>

      {combustiveis.length > 0 ? (
        <ul>
          {combustiveis.map((combustivel, index) => (
            <li key={`${combustivel}-${index}`}>
              {combustivel}
            </li>
          ))}
        </ul>
      ) : (
        <p>Não informados.</p>
      )}

      <p>
        <strong>Validação geográfica:</strong>{" "}
        {posto.validacao_geografica || "Não informada"}
      </p>

      <p>
        <strong>Classificação operacional:</strong>
      </p>

      <div
        className={`anp-classificacao anp-classificacao--${resumoClassificacao.classe}`}
      >
        <strong>{resumoClassificacao.titulo}</strong>
        <p>{resumoClassificacao.descricao}</p>
      </div>

      {alertas.length > 0 && (
        <ul className="anp-alertas">
          {alertas.map((alerta, index) => (
            <li key={`${alerta.codigo || "alerta"}-${index}`}>
              {alerta.historico
                ? `Registro possivelmente histórico: ${alerta.descricao}`
                : alerta.descricao}
            </li>
          ))}
        </ul>
      )}

      <p>
        <strong>Código da situação regulatória (ANP):</strong>{" "}
        {formatarValorOriginal(
          situacaoOriginal,
          situacaoPresente,
        )}
      </p>

      <p>
        <strong>Status SIGAF (original):</strong>{" "}
        {formatarValorOriginal(posto.status_sigaf, sigafPresente)}
      </p>

      <p>
        <strong>Observação original da ANP:</strong>{" "}
        {posto.observacao_historica
          ? "Registro possivelmente histórico; não confirma a situação atual. "
          : ""}
        {formatarValorOriginal(
          posto.observacao_anp,
          observacaoPresente,
        )}
      </p>

      <p>
        <strong>Inadimplência PMQC:</strong>{" "}
        {pmqcResumo}{" "}
        {pmqcPresente &&
          posto.inadimplencia_pmqc != null &&
          `Valor original: ${formatarValorOriginal(
            posto.inadimplencia_pmqc,
            true,
          )}`}
      </p>

      <hr />

      <small>
        Fonte: ANP. O índice cadastral é calculado pelo
        sistema, não é nota oficial, certificação de qualidade
        nem confirmação de regularidade. A ausência de alertas
        não comprova regularidade.
        Confirme a localização e a disponibilidade dos
        combustíveis antes de abastecer.
      </small>
    </div>
  );
}

const MarcadorPosto = memo(function MarcadorPosto({
  posto,
  position,
  icon,
}) {
  const popupRef = useRef(null);

  useEffect(() => {
    const popup = popupRef.current;
    if (!popup) return;

    const originalUpdate = popup.update;
    let scrollTop = 0;
    let restoreFrame = null;
    let scrollContent = null;

    const getContent = () =>
      popup
        .getElement()
        ?.querySelector(".leaflet-popup-content");

    const rememberScroll = () => {
      const content = getContent();
      if (content) scrollTop = content.scrollTop;
    };

    const attachScrollListener = () => {
      const content = getContent();
      if (!content || content === scrollContent) return;

      if (scrollContent) {
        scrollContent.removeEventListener("scroll", rememberScroll);
      }

      scrollContent = content;
      scrollContent.addEventListener("scroll", rememberScroll, {
        passive: true,
      });
    };

    popup.update = function updatePopupPreservingScroll() {
      const content = getContent();
      if (content) scrollTop = content.scrollTop;

      const result = originalUpdate.call(popup);
      attachScrollListener();

      if (restoreFrame != null) {
        cancelAnimationFrame(restoreFrame);
      }

      restoreFrame = requestAnimationFrame(() => {
        const updatedContent = getContent();
        if (updatedContent) {
          updatedContent.scrollTop = scrollTop;
        }
      });

      return result;
    };

    attachScrollListener();

    return () => {
      if (restoreFrame != null) {
        cancelAnimationFrame(restoreFrame);
      }
      scrollContent?.removeEventListener("scroll", rememberScroll);
      popup.update = originalUpdate;
    };
  }, []);

  return (
    <Marker position={position} icon={icon}>
      <Popup
        ref={popupRef}
        maxWidth={340}
        maxHeight={200}
        autoPan
        autoPanPadding={[12, 12]}
      >
        <PopupPosto posto={posto} />
      </Popup>
    </Marker>
  );
});

function MapaRota({ rota }) {
  const positions = useMemo(
    () =>
      (rota?.geometria || []).map(
        ([lon, lat]) => [lat, lon],
      ),
    [rota?.geometria],
  );

  const postos = useMemo(
    () =>
      Array.isArray(rota?.postos_anp)
        ? rota.postos_anp.flatMap((posto, index) => {
          if (
            !Number.isFinite(posto.latitude) ||
            !Number.isFinite(posto.longitude) ||
            Math.abs(posto.latitude) > 90 ||
            Math.abs(posto.longitude) > 180
          ) {
            return [];
          }

          return [{
            posto,
            position: [posto.latitude, posto.longitude],
            key: `${posto.cnpj ?? "posto"}-${posto.latitude}-${posto.longitude}-${index}`,
          }];
        })
        : [],
    [rota?.postos_anp],
  );

  const paradas = useMemo(
    () =>
      (rota?.paradas || []).map((parada) => ({
        parada,
        position: pontoNaDistancia(
          positions,
          parada.progresso_km,
        ),
      })),
    [positions, rota?.paradas],
  );

  if (!positions.length) {
    return <p>Mapa indisponível para este percurso.</p>;
  }

  return (
    <div>
      <MapContainer
        className="route-map"
        center={positions[0]}
        zoom={6}
      >
        <Enquadrar positions={positions} />

        <TileLayer
          attribution="© OpenStreetMap"
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />

        <Polyline
          positions={positions}
          pathOptions={opcoesLinhaRota}
        />

        {paradas.map(({ parada, position }) => (
          <CircleMarker
            key={parada.progresso_km}
            center={position}
            radius={7}
          >
            <Tooltip>
              Parada estimada: {parada.progresso_km} km.
              Confirme postos disponíveis.
            </Tooltip>
          </CircleMarker>
        ))}

        <GrupoPostos {...opcoesAgrupamento}>
          {postos.map(({ posto, position, key }) => (
            <MarcadorPosto
              key={key}
              posto={posto}
              position={position}
              icon={iconePosto}
            />
          ))}
        </GrupoPostos>
      </MapContainer>

      <div className="anp-legenda">
        <p>
          ⛽ <strong>{postos.length}</strong> postos ANP
          próximos ao percurso.
        </p>

        {rota.postos_anp_status === "parcial" && (
          <p>
            Consulta parcialmente disponível. Alguns
            postos podem não estar sendo exibidos.
          </p>
        )}

        {rota.postos_anp_status === "indisponivel" && (
          <p>
            Dados dos postos temporariamente
            indisponíveis. O percurso continua disponível.
          </p>
        )}

        {rota.postos_anp_status === "disponivel" &&
          postos.length === 0 && (
            <p>
              Nenhum posto com coordenadas disponíveis
              foi encontrado próximo ao percurso.
            </p>
          )}

        {postos.length > 0 && (
          <small>
            Clique em um grupo ou aproxime o mapa para
            visualizar postos individuais. Clique em um
            posto para consultar os dados cadastrais.
          </small>
        )}
      </div>
    </div>
  );
}

export default memo(MapaRota);