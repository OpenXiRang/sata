package Sata;

import ConfigReg::*;
import RegIf::*;
import SataLink::*;
import SataRegs::*;

typedef struct {
  Bool gen3Rate;
} SataCfg deriving (Bits, Eq);

interface SataIfc#(numeric type aw, numeric type dw, numeric type ncqDepth);
  interface RegIf#(aw, dw) regs;
  (* always_ready *) method Bool irq;
endinterface

module mkSata#(SataCfg cfg)(SataIfc#(aw, dw, ncqDepth))
    provisos (Mul#(TDiv#(dw, 8), 8, dw), Add#(_a, 8, aw), Add#(_w0, 32, dw));

  SataRegsIfc#(aw, dw) r <- mkSataRegs;
  Integer nNcq = valueOf(ncqDepth);
  Bit#(16) nq16 = fromInteger(nNcq);

  Reg#(Bit#(3))  oobR     <- mkConfigReg(0);
  Reg#(Bit#(32)) crcR     <- mkConfigReg(0);
  Reg#(Bool)     crcDoneR <- mkConfigReg(False);

  Reg#(Bool)     cmdP[2] <- mkCReg(2, False);
  Reg#(Bit#(8))  cmdV[2] <- mkCReg(2, 0);

  (* no_implicit_conditions, fire_when_enabled *)
  rule drive_regs;
    Bool ready = (oobR == 3'd3);
    r.arch_id_in(32'h0600_0089);
    r.cap_in({ 15'b0, pack(cfg.gen3Rate), nq16 });
    r.version_in(32'h0001_0000);
    r.crc_out_in(crcR);
    r.sts_in({ 26'b0, pack(crcDoneR), pack(cfg.gen3Rate && ready), pack(ready), oobR });
  endrule

  rule step_sata (cmdP[0]);
    cmdP[0] <= False;
    Bit#(8) c = cmdV[0];
    if (c == 8'h03) begin
      oobR     <= 0;
      crcR     <= 0;
      crcDoneR <= False;
    end else if (c == 8'h01) begin
      oobR <= nextOobState(oobR, r.rx_sig[0] == 1'b1, r.rx_sig[1] == 1'b1, r.rx_sig[2] == 1'b1);
    end else if (c == 8'h02) begin
      crcR     <= sataFisCrc32(r.tx_dword);
      crcDoneR <= True;
    end
  endrule

  interface RegIf regs;
    method ActionValue#(RegRsp#(dw)) access(RegReq#(aw, dw) req);
      Bit#(8) a = truncate(req.addr);
      if (req.write && r.ctrl[0] == 1'b1) begin
        Bit#(32) v = truncate(req.wdata);
        if (a == 8'h0C && v[7:0] != 0) begin
          cmdP[1] <= True;
          cmdV[1] <= v[7:0];
        end
      end
      let rsp <- r.regs.access(req);
      return rsp;
    endmethod
  endinterface

  method Bool irq = (oobR == 3'd3) && crcDoneR && (r.ctrl[1] == 1'b1);
endmodule

endpackage
