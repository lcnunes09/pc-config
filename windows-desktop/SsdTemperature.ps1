$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

public static class PcConfigNvme {
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern SafeFileHandle CreateFile(string path, uint access, uint share,
        IntPtr security, uint disposition, uint flags, IntPtr template);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool DeviceIoControl(SafeFileHandle disk, uint control,
        byte[] input, uint inputLength, [Out] byte[] output, uint outputLength,
        out uint returned, IntPtr overlapped);

    static void Write(byte[] buffer, int offset, int value) {
        Buffer.BlockCopy(BitConverter.GetBytes(value), 0, buffer, offset, 4);
    }

    public static int? Read(int diskNumber) {
        using (var disk = CreateFile(@"\\.\PhysicalDrive" + diskNumber, 0, 3, IntPtr.Zero, 3, 0, IntPtr.Zero)) {
            if (disk.IsInvalid) return null;
            // STORAGE_PROPERTY_QUERY (8 bytes) plus STORAGE_PROTOCOL_SPECIFIC_DATA (40 bytes).
            const int header = 8, protocolSize = 40, logSize = 512;
            foreach (int property in new[] { 50, 49 }) {
                var input = new byte[header + protocolSize + logSize];
                var output = new byte[input.Length];
                Write(input, 0, property);
                Write(input, header, 3);                // ProtocolTypeNvme
                Write(input, header + 4, 2);            // NVMeDataTypeLogPage
                Write(input, header + 8, 2);            // SMART / Health log page
                Write(input, header + 16, protocolSize);
                Write(input, header + 20, logSize);
                uint returned;
                if (!DeviceIoControl(disk, 0x002D1400, input, (uint)input.Length,
                    output, (uint)output.Length, out returned, IntPtr.Zero) || returned < header + protocolSize) continue;
                uint offset = BitConverter.ToUInt32(output, header + 16);
                uint length = BitConverter.ToUInt32(output, header + 20);
                if (length < 3 || offset < protocolSize || offset > returned - header - 3 ||
                    offset > output.Length - header - 3) continue;
                int kelvin = BitConverter.ToUInt16(output, header + (int)offset + 1);
                if (kelvin >= 200 && kelvin <= 450) return (int)Math.Round(kelvin - 273.15);
            }
        }
        return null;
    }
}
'@
Get-CimInstance Win32_DiskDrive -OperationTimeoutSec 5 | Where-Object { $_.Index -ge 0 } | ForEach-Object {
    $reading = [PcConfigNvme]::Read([int]$_.Index)
    if ($null -ne $reading) {
        [pscustomobject]@{ Name = $_.Model; Temperature = $reading; Source = 'NVMe SMART composite' }
    }
}
