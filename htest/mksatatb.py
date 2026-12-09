"""SATA behavioral testbench: OOB link sequence and Gf2 FIS CRC-32."""
import json
import pathlib
import sys

out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
out.mkdir(parents=True, exist_ok=True)
cfg = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
label = cfg.get("label", "")
k = cfg.get("knobs") or {}
ncq = int(k.get("ncqDepth", 8))
g3 = bool(k.get("gen3Rate", True))

(out / f"Sata{label}Tb.bsv").write_text(f'''package Sata{label}Tb;

import ConfigReg::*;
import RegIf::*;
import Sata::*;

(* synthesize *)
module mkSata{label}Tb(Empty);
  SataIfc#(8, 32, {ncq}) dut <- mkSata(SataCfg {{ gen3Rate: {str(g3).title()} }});
  Reg#(Bit#(8)) step <- mkConfigReg(0);
  Reg#(Bool) bad <- mkConfigReg(False);
  Reg#(Bool) irqObs <- mkConfigReg(False);
  Reg#(Bit#(16)) wdCyc <- mkConfigReg(0);

  rule watchdog;
    wdCyc <= wdCyc + 1;
    if (wdCyc > 500) begin $display("FAIL TIMEOUT SataTb"); $finish(1); end
  endrule

  rule obs_irq;
    irqObs <= dut.irq;
  endrule

  rule run;
    Bool failNow = False;
    case (step)
      0: noAction;
      1: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h00, write: True, wdata: 32'h3, wstrb: 4'hF }});
      end
      2: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h08, write: True, wdata: 32'h1, wstrb: 4'hF }}); // COMINIT
      end
      3: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h0C, write: True, wdata: 32'h1, wstrb: 4'hF }});
      end
      6: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h08, write: True, wdata: 32'h2, wstrb: 4'hF }}); // COMWAKE
      end
      7: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h0C, write: True, wdata: 32'h1, wstrb: 4'hF }});
      end
      10: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h08, write: True, wdata: 32'h4, wstrb: 4'hF }}); // ALIGN
      end
      11: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h0C, write: True, wdata: 32'h1, wstrb: 4'hF }});
      end
      14: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h04, write: True, wdata: 32'h0080_3027, wstrb: 4'hF }}); // FIS header
      end
      15: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h0C, write: True, wdata: 32'h2, wstrb: 4'hF }}); // CRC
      end
      18: begin
        let st <- dut.regs.access(RegReq {{ addr: 8'h14, write: False, wdata: 0, wstrb: 4'hF }});
        let cr <- dut.regs.access(RegReq {{ addr: 8'h10, write: False, wdata: 0, wstrb: 4'hF }});
        if (!irqObs || st.rdata[3] != 1'b1 || cr.rdata == 0) begin
          $display("FAIL sata st=%08h crc=%08h irq=%b", st.rdata, cr.rdata, irqObs); failNow = True;
        end
      end
      default: if (step >= 20) begin
        if (bad || failNow) $finish(1);
        else begin $display("PASS SataTb"); $finish(0); end
      end
    endcase
    if (failNow) bad <= True;
    step <= step + 1;
  endrule
endmodule

endpackage
''', encoding="utf-8", newline="\n")
