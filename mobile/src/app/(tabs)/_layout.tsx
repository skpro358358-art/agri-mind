import FontAwesome from "@expo/vector-icons/FontAwesome";
import { Tabs } from "expo-router";
import type { ColorValue } from "react-native";

import { C } from "@/components/ui";
import { LOGIN_ENABLED } from "@/lib/api";
import { useSession } from "@/lib/session";

type IconName = React.ComponentProps<typeof FontAwesome>["name"];
const icon = (name: IconName) => ({ color, size }: { color: ColorValue; size: number }) => (
  <FontAwesome name={name} size={size} color={String(color)} />
);

export default function TabLayout() {
  const { t, role } = useSession();
  const exporter = role === "EXPORTER" || role === "FPO";
  return (
    <Tabs screenOptions={{ headerShown: false, tabBarActiveTintColor: C.green, tabBarLabelStyle: { fontSize: 12, fontWeight: "700" },
                           tabBarStyle: { height: 64, paddingBottom: 8 } }}>
      <Tabs.Screen name="index" options={{ title: t("home"), tabBarIcon: icon("home") }} />
      <Tabs.Screen name="dashboard" options={{ title: t("dashTab"), tabBarIcon: icon("pie-chart") }} />
      <Tabs.Screen name="markets" options={{ title: t("markets"), tabBarIcon: icon("line-chart") }} />
      <Tabs.Screen name="advisor" options={{ title: t("advisorTab"), tabBarIcon: icon("balance-scale") }} />
      <Tabs.Screen name="dubai" options={{ title: t("dubaiTab"), tabBarIcon: icon("plane") }} />
      <Tabs.Screen name="supply" options={{ title: t("supplyTab"), tabBarIcon: icon("leaf") }} />
      <Tabs.Screen name="exports" options={{ title: t("exportsTab"), tabBarIcon: icon("globe"), href: exporter ? undefined : null }} />
      <Tabs.Screen name="alerts" options={{ title: t("alerts"), tabBarIcon: icon("bell"), href: LOGIN_ENABLED ? undefined : null }} />
      <Tabs.Screen name="settings" options={{ title: t("settings"), tabBarIcon: icon("cog") }} />
    </Tabs>
  );
}
