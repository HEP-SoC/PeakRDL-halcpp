// Generated with PeakRD-halcpp : https://github.com/Risto97/PeakRDL-halcpp
#ifndef __LEAF_B_HAL_H_
#define __LEAF_B_HAL_H_

#include <stdint.h>
#include "include/halcpp_base.h"

#if defined(__clang__)
#pragma clang diagnostic ignored "-Wundefined-var-template"
#endif

namespace leaf_b_nm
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


    
    template <uint32_t BASE, uint32_t WIDTH, typename PARENT_TYPE>
    class DATA : public halcpp::RegRW<BASE, WIDTH, PARENT_TYPE>
    {
    public:
        using TYPE = DATA<BASE, WIDTH, PARENT_TYPE>;

        static halcpp::FieldRW<0, 15, TYPE> d;

        using halcpp::RegRW<BASE, WIDTH, PARENT_TYPE>::operator=;
    };



}


template <uint32_t BASE, typename PARENT_TYPE>
class LEAF_B_HAL : public AddrmapNode<BASE, PARENT_TYPE>
{
public:
    using TYPE = LEAF_B_HAL<BASE, PARENT_TYPE>;

    static leaf_b_nm::CTRL_T<0x0, 3, TYPE> ctrl;
    static halcpp::RegArrayNode<leaf_b_nm::DATA, 0x10, 16, 4, TYPE , 8> data;
};

#endif // !__LEAF_B_HAL_H_
