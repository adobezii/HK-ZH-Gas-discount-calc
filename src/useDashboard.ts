import { useEffect, useMemo, useState } from "react";
import { calculateQuotes, HOME_STATIONS, minimumBreakEven, rankComparison } from "./calc";
import {
  citySnapshot,
  createDefaultConfig,
  localDateString,
  withCalibratedDate,
} from "./data";
import {
  fallbackLivePrices,
  fetchFxRate,
  fetchLivePrices,
  fetchRuntimeSnapshot,
  loadCachedFxRate,
  loadCachedLivePrices,
  loadCachedSnapshot,
  saveCachedFxRate,
  saveCachedLivePrices,
} from "./livePrices";
import { clearConfig, loadConfig, saveConfig } from "./storage";
import type { CityPriceSnapshot, DashboardConfig, LivePrices } from "./types";

export type LiveStatus = "idle" | "loading" | "ready" | "error";

export function useDashboard() {
  const [config, setConfig] = useState<DashboardConfig>(() => {
    const initial = loadConfig();
    if (initial.fxMode !== "manual") {
      const cachedFx = loadCachedFxRate();
      if (cachedFx) return { ...initial, fx: cachedFx.rate };
    }
    return initial;
  });
  const [live, setLive] = useState<LivePrices>(() => loadCachedLivePrices() ?? fallbackLivePrices);
  const [snapshot, setSnapshot] = useState<CityPriceSnapshot>(loadCachedSnapshot);
  const [status, setStatus] = useState<LiveStatus>("idle");
  const [fxAsOf, setFxAsOf] = useState<string | undefined>(() => loadCachedFxRate()?.effectiveAt);

  useEffect(() => {
    saveConfig(config);
  }, [config]);

  useEffect(() => {
    if (config.dateMode !== "auto") return;
    const syncDate = () => {
      const today = localDateString();
      setConfig((current) =>
        current.dateMode === "auto" && current.date !== today
          ? withCalibratedDate(current, today)
          : current,
      );
    };
    syncDate();
    const timer = window.setInterval(syncDate, 60_000);
    const onVisibility = () => {
      if (document.visibilityState === "visible") syncDate();
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [config.dateMode]);

  const refreshLive = async () => {
    setStatus("loading");
    try {
      const fresh = await fetchLivePrices();
      saveCachedLivePrices(fresh);
      setLive(fresh);
      setStatus("ready");
    } catch {
      setStatus("error");
    }
  };

  useEffect(() => {
    void refreshLive();
    void fetchRuntimeSnapshot().then((fresh) => {
      if (fresh) setSnapshot(fresh);
    });
  }, []);

  useEffect(() => {
    if (config.fxMode === "manual") return;
    let active = true;
    const refresh = () => void fetchFxRate().then(({ rate, effectiveAt }) => {
      if (!active) return;
      saveCachedFxRate(rate, effectiveAt);
      setConfig((current) => current.fxMode === "manual" ? current : { ...current, fx: rate });
      setFxAsOf(effectiveAt);
    }).catch(() => {});
    refresh();
    const timer = window.setInterval(refresh, 60 * 60_000);
    return () => { active = false; window.clearInterval(timer); };
  }, [config.fxMode]);

  const quotes = useMemo(
    () => rankComparison(calculateQuotes(config, live, snapshot).filter((quote) => HOME_STATIONS.includes(quote.stationId))),
    [config, live, snapshot],
  );
  const best = useMemo(
    () => quotes.reduce((winner, item) => (item.totalHkd < winner.totalHkd ? item : winner)),
    [quotes],
  );
  // 拆離 config.liters 依賴，調整油量時不重複計算珠海打和升數
  const breakEven = useMemo(
    () => minimumBreakEven(config, live, snapshot),
    [config.fx, config.date, config.globalCity, config.hkShell, config.hkCaltex, config.gdShell, live, snapshot],
  );

  return {
    config,
    setConfig,
    live,
    snapshot,
    status,
    quotes,
    best,
    breakEven,
    fxAsOf,
    refreshLive,
    setManualDate: (date: string) => {
      setConfig((current) => ({
        ...withCalibratedDate(current, date),
        dateMode: "manual",
      }));
    },
    useAutomaticDate: () => {
      setConfig((current) => ({
        ...withCalibratedDate(current, localDateString()),
        dateMode: "auto",
      }));
    },
    resetAll: () => {
      clearConfig();
      setConfig(createDefaultConfig());
    },
  };
}

export type DashboardModel = ReturnType<typeof useDashboard>;
