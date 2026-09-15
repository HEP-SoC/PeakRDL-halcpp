// Generated with PeakRD-halcpp : https://github.com/Risto97/PeakRDL-halcpp
#ifndef __LEAF_A_HAL_H_
#define __LEAF_A_HAL_H_

#include <stdint.h>
#include "include/halcpp_base.h"

#if defined(__clang__)
#pragma clang diagnostic ignored "-Wundefined-var-template"
#endif

namespace leaf_a_nm
{
    class led_mode_e
    {
    public:
        static const halcpp::Const<2, 0> OFF; // LED off
        static const halcpp::Const<2, 1> ON; // LED on
        static const halcpp::Const<2, 2> BLINK; // LED blinking
    };

    /*
     * Block control register
     */
    template <uint32_t BASE, uint32_t WIDTH, typename PARENT_TYPE>
    class CTRL_T : public halcpp::RegRW<BASE, WIDTH, PARENT_TYPE>
    {
    public:
        using TYPE = CTRL_T<BASE, WIDTH, PARENT_TYPE>;

        static halcpp::FieldRW<0, 0, TYPE> en;
        static halcpp::FieldRW<1, 2, TYPE> mode;

        using halcpp::RegRW<BASE, WIDTH, PARENT_TYPE>::operator=;
    };


    /*
     * Status register
     */
    template <uint32_t BASE, uint32_t WIDTH, typename PARENT_TYPE>
    class STATUS_T : public halcpp::RegRO<BASE, WIDTH, PARENT_TYPE>
    {
    public:
        using TYPE = STATUS_T<BASE, WIDTH, PARENT_TYPE>;

        static halcpp::FieldRO<0, 0, TYPE> busy;
        static halcpp::FieldRO<8, 15, TYPE> err_cnt;
    };


    
    template <uint32_t BASE, uint32_t WIDTH, typename PARENT_TYPE>
    class CMD : public halcpp::RegWO<BASE, WIDTH, PARENT_TYPE>
    {
    public:
        using TYPE = CMD<BASE, WIDTH, PARENT_TYPE>;

        static halcpp::FieldWO<0, 7, TYPE> cmd;

        using halcpp::RegWO<BASE, WIDTH, PARENT_TYPE>::operator=;
    };



    
    template <uint32_t BASE, uint32_t WIDTH, typename PARENT_TYPE>
    class GAIN : public halcpp::RegRW<BASE, WIDTH, PARENT_TYPE>
    {
    public:
        using TYPE = GAIN<BASE, WIDTH, PARENT_TYPE>;

        static halcpp::FieldRW<0, 11, TYPE> gain;

        using halcpp::RegRW<BASE, WIDTH, PARENT_TYPE>::operator=;
    };


    
    template <uint32_t BASE, uint32_t WIDTH, typename PARENT_TYPE>
    class COEF : public halcpp::RegRW<BASE, WIDTH, PARENT_TYPE>
    {
    public:
        using TYPE = COEF<BASE, WIDTH, PARENT_TYPE>;

        static halcpp::FieldRW<0, 31, TYPE> val;

        using halcpp::RegRW<BASE, WIDTH, PARENT_TYPE>::operator=;
    };

    /*
 * Per-channel registers
 */
    template <uint32_t BASE, typename PARENT_TYPE>
    class CHAN_RF : public halcpp::RegfileNode<BASE, PARENT_TYPE>
    {
    public:
        using TYPE = CHAN_RF<BASE, PARENT_TYPE>;


        static GAIN<0x0, 12, TYPE> gain;

        static halcpp::RegArrayNode<leaf_a_nm::COEF, 0x10, 32, 4, TYPE , 4> coef;
    };

    template <uint32_t BASE, uint32_t SIZE, typename PARENT_TYPE>
    class BUF : public halcpp::MemNode<BASE, SIZE, PARENT_TYPE>
    {

    };
}

/*
 * Leaf A
 */
template <uint32_t BASE, typename PARENT_TYPE>
class LEAF_A_HAL : public AddrmapNode<BASE, PARENT_TYPE>
{
public:
    using TYPE = LEAF_A_HAL<BASE, PARENT_TYPE>;

    static leaf_a_nm::CTRL_T<0x0, 3, TYPE> ctrl;
    static leaf_a_nm::STATUS_T<0x4, 16, TYPE> status;
    static leaf_a_nm::CMD<0x8, 8, TYPE> cmd;
    static halcpp::RegfileArrayNode<leaf_a_nm::CHAN_RF, 0x100, 64, TYPE , 2> chan;
    static leaf_a_nm::BUF<0x1000, 256, TYPE> buf;
};

#endif // !__LEAF_A_HAL_H_
