import { useEffect, useRef, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { router, useFocusEffect } from 'expo-router';
import { useCallback } from 'react';
import { cancelScan, deliverScan } from '@/lib/scan';
import { Btn, Field, T } from '@/components/ui';

export default function Scan() {
  const [perm, requestPerm] = useCameraPermissions();
  const [active, setActive] = useState(true);
  const [manual, setManual] = useState('');
  const done = useRef(false);
  useFocusEffect(useCallback(() => { setActive(true); return () => setActive(false); }, []));
  useEffect(() => () => { if (!done.current) cancelScan(); }, []);

  function finish(code: string) {
    if (done.current || !code.trim()) return;
    done.current = true;
    deliverScan(code.trim());
    router.back();
  }

  return (
    <View style={{ flex: 1, backgroundColor: '#000' }}>
      {perm?.granted && active ? (
        <CameraView style={StyleSheet.absoluteFill} facing="back"
          barcodeScannerSettings={{ barcodeTypes: ['qr', 'code128', 'code39', 'code93', 'ean13', 'ean8', 'upc_a', 'upc_e', 'datamatrix', 'itf14', 'pdf417'] }}
          onBarcodeScanned={({ data }) => finish(data)} />
      ) : null}
      <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center' }} pointerEvents="none">
        <View style={{ width: 260, height: 160, borderWidth: 2, borderColor: '#fff', borderRadius: 14, opacity: 0.85 }} />
        <T color="#fff" style={{ marginTop: 14 }}>Đưa mã vạch / QR / serial vào khung</T>
      </View>
      <View style={{ padding: 16, paddingBottom: 40, gap: 10, backgroundColor: 'rgba(0,0,0,.6)' }}>
        {!perm?.granted ? (
          <Btn icon="camera" title={perm?.canAskAgain === false ? 'Hãy cấp quyền camera trong Cài đặt' : 'Cho phép dùng camera'} onPress={requestPerm} />
        ) : null}
        <Field placeholder="Hoặc gõ mã thủ công" value={manual} onChangeText={setManual} autoCapitalize="characters" onSubmitEditing={() => finish(manual)} returnKeyType="done" />
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <Btn kind="ghost" title="Đóng" onPress={() => router.back()} style={{ flex: 1 }} />
          <Btn title="Dùng mã này" onPress={() => finish(manual)} disabled={!manual.trim()} style={{ flex: 1 }} />
        </View>
      </View>
    </View>
  );
}
