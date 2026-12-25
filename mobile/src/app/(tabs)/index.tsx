// Home: one card per chosen market with the latest price, 7/14/28-day forecast, trend, alert, and a Listen button.
import { Redirect, router } from "expo-router";

import { CropPicker } from "@/components/CropPicker";
import { MarketCard } from "@/components/MarketCard";
import { BigButton, Card, ErrorBox, H1, Loading, P, Screen, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { uniqueMarkets } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { AlertItem, Me } from "@/lib/types";

export default function Home() {
  const { t, lang, crop, guest, pendingMarkets } = useSession();
  const data = useAsync(async () => {
    if (guest) {      // no account: the markets chosen on this device, no personal alerts
      return { me: { subscriptions: pendingMarkets.map((market_id) => ({ market_id })) }, alerts: [] as AlertItem[] };
    }
    const [me, alerts] = await Promise.all([api.me(), api.alerts(lang).catch(() => null)]);
    return { me: me.data, alerts: alerts?.data ?? [] };
  }, [lang, guest, pendingMarkets.join(",")]);

  if (!guest && data.data?.me && (data.data.me as Me).profile_complete === false) return <Redirect href="/profile" />;
  return (
    <Screen>
      <H1>{t("appName")}</H1>
      <CropPicker />
      {data.loading && !data.data ? <Loading /> : data.error || !data.data ? <ErrorBox onRetry={data.reload} error={data.error} /> : (
        data.data.me.subscriptions.length === 0 ? (
          <Card>
            <P>{t("noMarkets")}</P>
            <BigButton label={t("addMarkets")} onPress={() => router.push("/(tabs)/markets")} />
          </Card>
        ) : uniqueMarkets(data.data.me.subscriptions).map((s) => (
          <MarketCard key={s.market_id} id={s.market_id}
            alertText={data.data?.alerts.find((a) => a.market_id === s.market_id && (!a.commodity || a.commodity === crop))?.text} />
        ))
      )}
      <P muted>{t("disclaimer")}</P>
    </Screen>
  );
}

