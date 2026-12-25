import { Text } from "react-native";

import { C, Card, ErrorBox, H1, Loading, P, Screen, SignInCard, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { dayMonth } from "@/lib/format";
import { useSession } from "@/lib/session";

const ICON = { CRITICAL: "🔴", WARN: "🟠", INFO: "🔵" } as const;

export default function Alerts() {
  const { t, lang, guest } = useSession();
  const a = useAsync(() => (guest ? Promise.resolve([]) : api.alerts(lang).then((r) => r.data)), [lang, guest]);
  if (guest) return <Screen><H1>{t("alerts")}</H1><SignInCard /></Screen>;
  return (
    <Screen>
      <H1>{t("alerts")}</H1>
      {a.loading && !a.data ? <Loading /> : a.error ? <ErrorBox onRetry={a.reload} error={a.error} /> : !a.data?.length ? <P muted>{t("noAlerts")}</P> :
        a.data.map((x, i) => (
          <Card key={i}>
            <Text style={{ fontSize: 15, color: C.muted, fontWeight: "700" }}>{ICON[x.severity]} {dayMonth(x.date, lang)}</Text>
            <P>{x.text}</P>
          </Card>
        ))}
    </Screen>
  );
}
