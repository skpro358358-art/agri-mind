import FontAwesome from "@expo/vector-icons/FontAwesome";
import { Tabs } from "expo-router";
import type { ColorValue } from "react-native";

import { TAB_COLOR, tint, type TabName } from "@/lib/theme";
import { LOGIN_ENABLED } from "@/lib/api";
import { useSession } from "@/lib/session";

type IconName = React.ComponentProps<typeof FontAwesome>["name"];
/** Each tab keeps its own colour: full colour when open, softer when not. */
const tab = (screen: TabName, title: string, name: IconName, extra: object = {}) => ({
  title,
  tabBarIcon: ({ focused, size }: { color: ColorValue; focused: boolean; size: number }) => (
    <FontAwesome name={name} size={size} color={focused ? TAB_COLOR[screen] : tint(TAB_COLOR[screen], 0.6)} />
  ),
  tabBarActiveTintColor: TAB_COLOR[screen],
  tabBarInactiveTintColor: tint(TAB_COLOR[screen], 0.75),
  tabBarActiveBackgroundColor: tint(TAB_COLOR[screen], 0.12),
  ...extra,
});

export default function TabLayout() {
  const { t, role } = useSession();
  const exporter = role === "EXPORTER" || role === "FPO";
  return (
    <Tabs screenOptions={{ headerShown: false, tabBarLabelStyle: { fontSize: 12, fontWeight: "700" },
                           tabBarStyle: { height: 64, paddingBottom: 8 } }}>
      <Tabs.Screen name="index" options={tab("index", t("home"), "home")} />
      <Tabs.Screen name="dashboard" options={tab("dashboard", t("dashTab"), "pie-chart")} />
      <Tabs.Screen name="markets" options={tab("markets", t("markets"), "line-chart")} />
      <Tabs.Screen name="advisor" options={tab("advisor", t("advisorTab"), "balance-scale")} />
      <Tabs.Screen name="global" options={tab("global", t("globalTab"), "plane")} />
      <Tabs.Screen name="supply" options={tab("supply", t("supplyTab"), "leaf")} />
      <Tabs.Screen name="exports" options={tab("exports", t("exportsTab"), "globe", { href: exporter ? undefined : null })} />
      <Tabs.Screen name="alerts" options={tab("alerts", t("alerts"), "bell", { href: LOGIN_ENABLED ? undefined : null })} />
      <Tabs.Screen name="settings" options={tab("settings", t("settings"), "cog")} />
    </Tabs>
  );
}
